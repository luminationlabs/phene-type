"""The corner-orientation probe: the cut plane at a corner, as ink.

Inspection of the draft serif builds found K's arm, k's leg and x's
terminals carrying a VERTICAL serif where every serif face draws a horizontal
head or foot, and traced it to the language: a node on two frame limits falls
through ARCHITECTURE §5.2's frame-limit rule to the perpendicular tie-break
(``resolver/resolve.py:_shear_reference``).  Tier 1 could not see it because
cut-plane orientation was not a measured quantity.  It became one, so that the
tie-break rule is checked by measurement and the next such rule fails a gate
rather than waiting for an eye (``docs/research/EVALUATION-POPULATION.md``
§4.1).

What each test below pins:

* the 24 rows are in the bound artifact, over the bound population, and
  ``phene-type evidence`` can re-check them;
* **the population's answer**: at every one of the 24 corners, every face
  that reads at all draws a horizontal face -- no vertical, no perpendicular,
  no pointed terminal in 1,716 readings -- and the artifact's own ``max``
  says so, which is the number the corner rule is checked against;
* **where our own build sits**: the shipped grotesque resolved K's arm
  VERTICAL and the probe read its sliver far outside the population's own
  maximum -- the gate failing on the defect rather than waiting for an eye.
  The arm reads flat now, and the test keeps the diagnosis value beside the
  assertion;
* the probe reproduces its published numbers on the cheap half of its
  replication set.

Record: ``docs/research/EVALUATION-POPULATION.md`` §4.4.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from phene_type.schema.evidence_check import default_verdicts_path, load_wide
from conftest import requires_replication_set
from snapshot import snapshot

TOOLS = Path(__file__).resolve().parents[1] / "tools"
BATCH = "corner-orientation"

#: below this a face is "horizontal" in the probe's own census; the
#: population's largest reading at any corner is well under it
HORIZONTAL_DEG = 22.5


@pytest.fixture(scope="module")
def wide():
    return load_wide()


@pytest.fixture(scope="module")
def probe():
    """The probe module itself, imported the way the tools import each other."""
    sys.path.insert(0, str(TOOLS))
    import measure_corner_orientation  # noqa: E402

    return measure_corner_orientation


@pytest.fixture(scope="module")
def rows(probe):
    return list(probe.NEW_ROWS)


@pytest.fixture(scope="module")
def blob():
    """The probe's per-face table -- UNTRACKED and gitignored
    (BOUNDARIES §3), so the census tests skip without it.  Every
    load-bearing claim is asserted against `verdicts.json` and
    `domains.json`, which are tracked."""
    path = default_verdicts_path().with_name("corner-orientation.json")
    if not path.exists():
        pytest.skip("refdata/wide/corner-orientation.json not present "
                    "(gitignored; run tools/measure_corner_orientation.py)")
    return json.loads(path.read_text(encoding="utf-8"))


# ---------------------------------------------------------------------------
# the landing
# ---------------------------------------------------------------------------

def test_co_the_batch_owns_24_rows_of_the_artifact(rows):
    """The rows tagged `corner-orientation` are these 24, and no other.

    There is no landing order to assert: under BOUNDARIES §2 rule 7's
    amendment `verdicts.json` is regenerated whole by
    `tools/regenerate_evidence.py`, sorted by measure name.  The set claim,
    and the typing of each row, are what are load-bearing.
    """
    all_rows = json.loads(default_verdicts_path().read_text(encoding="utf-8"))
    landed = [r for r in all_rows if r.get("batch") == BATCH]
    assert sorted(r["measure"] for r in landed) == sorted(rows)
    assert {r["corpus"] for r in landed} == {"wide2"}
    domains = json.loads(
        default_verdicts_path().with_name("domains.json").read_text())["measures"]
    for row in landed:
        entry = domains[row["measure"]]
        assert entry["domain"] == "angle"
        assert entry["space"] == "ink"
        assert entry["subject"] == row["measure"].split("_", 1)[0]


def test_co_every_row_is_a_degree_row_over_the_bound_population(wide, rows):
    """No subset rows.  The n's under 72 are guard skips on single faces
    (a k whose arm is not separable in the band on ten faces, one K, one k
    leg), never a population chosen by the probe."""
    for measure in rows:
        row = wide.rows[measure]
        assert row["unit"] == "deg"
        assert "SUBSET-POPULATION" not in row.get("flags", ())
        assert row["n"] >= 62, measure
    assert wide.rows["K_leg_shear_plane_deg"]["n"] == 72
    for glyph in "xXvVwWyY":
        for measure in rows:
            if measure.startswith(f"{glyph}_"):
                assert wide.rows[measure]["n"] == 72, measure


# ---------------------------------------------------------------------------
# the population's answer
# ---------------------------------------------------------------------------

def test_co_no_face_in_the_population_draws_a_corner_vertical(wide, rows):
    """The finding, from the artifact's own numbers.

    At every corner the population's LARGEST reading is under 22.5 degrees:
    nobody draws a vertical face (90) and nobody cuts square to the stroke
    (90 minus the stroke angle, 30-50 at these terminals).  The verdict
    column says FREE, because ``analyze_wide`` scales its tolerance to a
    quarter of the mean and these means sit under 2 degrees; the claim the
    corner rule is checked against is the ``max``, not the verdict.
    """
    for measure in rows:
        row = wide.rows[measure]
        assert row["max"] < HORIZONTAL_DEG, (measure, row["max"])
        assert row["mean"] < 3.0, (measure, row["mean"])
        assert row["verdict"] == "FREE"
        # and the serif class -- the faces the defect showed up against --
        # draws it as flat as the sans faces do
        serif = row["classes"]["serif"]
        assert serif["n"] >= 27
        assert serif["max"] < HORIZONTAL_DEG


def test_co_the_census_is_unanimous(blob, probe):
    """The probe's own per-face classification: horizontal everywhere.

    Every reading over the 24 terminals and the whole population; not one
    vertical, perpendicular, oblique or pointed.
    """
    total = 0
    for key, *_ in probe.TERMINALS:
        per = blob["census"][key]["all"]
        assert per["vertical"] == 0, key
        assert per["perpendicular"] == 0, key
        assert per["oblique"] == 0, key
        assert per["pointed"] == 0, key
        total += per["horizontal"]
    snapshot("horizontal readings", total)


# ---------------------------------------------------------------------------
# where our own build sits -- the gate
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def ours(probe):
    """The shipped grotesque, built as the probe builds it (seed 7)."""
    name, renderer, genome = probe.OURS_BUILDS[0]
    assert name == "grotesque"
    return probe.build_ours(renderer, genome)


def test_co_our_K_arm_resolves_horizontal_and_reads_flat(ours, probe, wide):
    """The defect, as a number the population contradicts -- and its fix.

    K's arm is authored at ``{h: inboard(right), v: top}``.  When §5.2's fit
    condition declines the cap plane there, the perpendicular tie-break picks
    VERTICAL, and the probe read the sliver that makes at **89.87 degrees**,
    far outside the population's own maximum.  The lateral overflow inset
    brings the node inboard, the arm takes the cap plane, and the face reads
    flat.  The diagnosis value is kept in ``EXPECTED``'s comment and here.
    """
    terminal = next(t for t in ours.resolved["K"].terminals
                    if t.segment.startswith("K.arm"))
    assert terminal.shear_reference == "horizontal"
    got = probe.measure_ours(ours)
    reading = round(got["K_arm"]["cut_plane_deg"], 2)
    # The genome holds K's class a little off the grotesque cluster's mean,
    # inside the cluster's own range, because AT the mean the probe's
    # straight-line fit across its band no longer converges and this row is
    # not read at all.  The claim: horizontal, and flat.
    assert reading == probe.EXPECTED["K_arm"]["ours/grotesque"]
    snapshot("K arm cut plane deg", reading, tol=0.01)
    assert got["K_arm"]["kind"] == "horizontal"
    assert reading < wide.rows["K_arm_shear_plane_deg"]["max"]
    diagnosis = 89.87                         # what the sliver read, kept
    assert diagnosis > wide.rows["K_arm_shear_plane_deg"]["max"]


def test_co_our_24_corners_read_horizontal(ours, probe):
    """Every corner resolves horizontal in the shipped grotesque and reads as
    the population reads: under a tenth of a degree."""
    got = probe.measure_ours(ours)
    for key, *_ in probe.TERMINALS:
        assert got[key]["kind"] == "horizontal", key
        assert got[key]["cut_plane_deg"] < 0.1, key
        expected = probe.EXPECTED[key]["ours/grotesque"]
        assert round(got[key]["cut_plane_deg"], 2) == expected, key


# ---------------------------------------------------------------------------
# the reproduction guard
# ---------------------------------------------------------------------------

@requires_replication_set   # the rule resolves the set only where the fonts and the embedding are
def test_co_the_probe_reproduces_its_published_replication_readings(probe):
    """`python tools/measure_corner_orientation.py --check` runs this and the
    two builds besides; the reference half is the part cheap enough for the
    suite, and it is the half that pins the METHOD.  The serif faces are in
    it so the guard cannot pass with the serif region deleted.
    """
    faces = {label: probe._readings(probe.measure_face(profile))
             for label, profile in probe.replication_profiles()}
    from phene_type.evaluate import subsets
    roles = {role for role, *_ in subsets.reference_roles(
        refdata=Path(__file__).resolve().parents[1] / "refdata")}
    assert set(faces) == roles
    for key, *_ in probe.TERMINALS:
        for face, expected in probe.EXPECTED[key].items():
            if face.startswith("ours/"):
                continue
            assert faces[face].get(key) == expected, (key, face)
