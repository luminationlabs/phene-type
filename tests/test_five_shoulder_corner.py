"""The corner diagnosis: five's shoulder, measured as ink.

Five's ``departs:`` adoption came with a testable hypothesis -- that the
corner between the straight segment and the bowl stands too high -- about
a corner placed by ``observed(five_shoulder_spring)``, a **skeleton** row
nothing had ever measured as **ink**.

The finding, and what each test below pins:

* the row's 0.60 was a faithful reading of the shoulder's **inner corner** --
  an ink landmark -- spent by the corpus as the junction's **centreline**,
  which is half a stroke width away.  Re-placed **0.60 -> 0.55** from the
  per-reference readings the row never had;
* the two probe rows are in the bound artifact, over the bound population, and
  ``phene-type evidence`` can re-check them;
* the probe module still reproduces its published numbers on the reference
  half of its replication set -- the half cheap enough to stand in the suite,
  and the half that pins the METHOD.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from phene_type.model.observations import OBSERVATION_KINDS
from phene_type.schema.evidence_check import default_verdicts_path, load_wide
from phene_type.schema.loader import corpus_root, load_corpus
from conftest import requires_replication_set
from snapshot import snapshot

TOOLS = Path(__file__).resolve().parents[1] / "tools"

#: the rows tagged `five-corner`, and nothing else carries the tag.
CORNER_ROWS = {
    "five_corner_v_over_ink_height",
    "five_shoulder_centre_v_over_ink_height",
}


@pytest.fixture(scope="module")
def wide():
    return load_wide()


@pytest.fixture(scope="module")
def corpus():
    return load_corpus()


@pytest.fixture(scope="module")
def ledger(corpus):
    return corpus.observations


@pytest.fixture(scope="module")
def probe():
    """The probe module itself, imported the way the tools import each other."""
    sys.path.insert(0, str(TOOLS))
    import measure_five_corner  # noqa: E402

    return measure_five_corner


# ---------------------------------------------------------------------------
# the landing
# ---------------------------------------------------------------------------

def test_fc_the_batch_owns_two_rows_of_the_artifact():
    """The rows tagged `five-corner` are these two, and nothing else.

    There is no landing order to assert: under BOUNDARIES §2 rule 7's
    amendment `verdicts.json` is regenerated whole by
    `tools/regenerate_evidence.py`, sorted by measure name.
    """
    rows = json.loads(default_verdicts_path().read_text(encoding="utf-8"))
    landed = [r for r in rows if r.get("batch") == "five-corner"]
    assert {r["measure"] for r in landed} == CORNER_ROWS
    assert {r["corpus"] for r in landed} == {"wide2"}
    domains = json.loads(
        default_verdicts_path().with_name("domains.json").read_text())["measures"]
    for row in landed:
        assert row["measure"] in domains, row["measure"]
        assert domains[row["measure"]]["subject"] == "five"
        assert domains[row["measure"]]["space"] == "ink"


def test_fc_both_rows_are_over_the_bound_population(wide):
    """Neither row is a subset row, and the two n's differ by construction.

    The outer corner needs only the drop's LEFT edge, so it reads on every
    face; the centreline needs the right edge too, and three faces carry a
    serif or a flag there inside the reference band.  The guard is applied per
    edge rather than per face, so the outer-corner quantity keeps all 72.
    """
    outer = wide.rows["five_corner_v_over_ink_height"]
    centre = wide.rows["five_shoulder_centre_v_over_ink_height"]
    assert outer["n"] == 72
    snapshot("five shoulder centre row n", centre["n"])
    for row in (outer, centre):
        assert row["verdict"] == "FREE"
        assert row["unit"] == "frac"
        assert "SUBSET-POPULATION" not in row.get("flags", ())
    # the corner is BELOW the centreline in the population, which is the
    # geometry the whole diagnosis turns on: the drop-to-bowl turn is a LEFT
    # turn, so the drop's own left edge is the OUTER side of the corner
    assert outer["mean"] < centre["mean"]


# ---------------------------------------------------------------------------
# the re-placement
# ---------------------------------------------------------------------------

def test_fc_the_row_states_the_centreline_separately(ledger):
    """The row that was one approximate band is three separated readings.

    The probe is run over the whole 72-face population rather than three
    faces, the verdict is FREE, and the row is the population's own row --
    `five_shoulder_centre_v_over_ink_height` -- as a `kind: neutral` at its
    mean.  What is asserted is that the corner and the
    centreline are separate quantities, and that five's shoulder reads the
    centreline one.
    """
    assert "five_shoulder_spring" not in ledger.rows
    row = ledger.rows["five_shoulder_centre_v_over_ink_height"]
    assert row.kind == "neutral"
    snapshot("five_shoulder_centre_v neutral", float(row.value))


def test_fc_the_row_left_the_band_form(ledger):
    """No row can carry a band, because no kind of row could.

    Every band-form row became a population row, so the band form had no
    occupant left and the ``sample`` kind was deleted, ``band:`` and all.
    "No shipped row is still a band" is stated by the language itself rather
    than asserted row by row.
    """
    assert "sample" not in OBSERVATION_KINDS
    assert not [row for row in ledger.rows.values()
                if row.kind not in OBSERVATION_KINDS]


def test_fc_fives_shoulder_still_cites_the_row(corpus):
    """The fix is the row's value, not a new number in the description."""
    five = corpus.characters["five"].alternates["plain"]
    shoulder = five.nodes["shoulder"]
    assert shoulder.junction == "joint"
    # The row is FREE over the population, so the citation is the declared
    # DOF its verdict earns; the number still comes from the ledger and not
    # from the description.
    # The description declares the FREEDOM and the binding names the row -- so
    # the assertion that "the number still comes from the ledger" is made in
    # the two places that say it: the site's own text, and the Origin the join
    # left on it.  The corpus states the domain the freedom is read in too.
    assert shoulder.at_v.source == "axis(dof(shoulder_spring))"
    assert corpus.bindings.get("shoulder_spring").rows[""] == \
        "five_shoulder_centre_v_over_ink_height"
    assert shoulder.at_v.origin.key == "five_shoulder_centre_v_over_ink_height"
    assert shoulder.at_v.origin.kind == "neutral"
    assert shoulder.at_v.form.default == \
        corpus.observations.rows["five_shoulder_centre_v_over_ink_height"].value


def test_fc_no_corpus_comment_names_a_reference_face():
    """BOUNDARIES §4.3, over the whole of five.yaml.

    The check runs over the FILE -- every line of it, comment and body alike
    -- rather than anchoring on a named comment block.  A glyph file keeps
    only a short header saying what the description says, so a check anchored
    on a block would raise ``ValueError`` the day that block went rather than
    report a finding.  Over the whole file it is strictly stronger and cannot
    go stale the same way.
    """
    from phene_type.model.population import face_names

    text = (corpus_root() / "digits" / "five.yaml").read_text(encoding="utf-8")
    refdata = Path(__file__).resolve().parents[1] / "refdata"
    for name in face_names(refdata):
        assert name not in text, name


# ---------------------------------------------------------------------------
# the reproduction guard
# ---------------------------------------------------------------------------

@requires_replication_set   # the rule resolves the set only where the fonts and the embedding are
def test_fc_the_probe_reproduces_its_published_reference_readings(probe):
    """`python tools/measure_five_corner.py --check` runs this and our own
    build besides; the reference half is the part cheap enough for the suite,
    and it is the half that pins the METHOD.
    """
    faces = {label: probe.measure_face(profile)
             for label, profile in probe._ref_profiles()}
    from phene_type.evaluate import subsets
    assert set(faces) == {role for role, *_ in subsets.reference_roles(
        refdata=Path(__file__).resolve().parents[1] / "refdata")}
    for published, measure in (
            ("outer", "five_corner_v_over_ink_height"),
            ("inner", "five_corner_inner_v_over_height"),
            ("centre", "five_shoulder_centre_v_over_ink_height"),
            ("centre_perp", "five_shoulder_centre_perp_v_over_height")):
        for face, expected in probe.EXPECTED[published].items():
            if face == "ours":
                continue
            assert round(faces[face][measure], 4) == expected, (published, face)


def test_fc_the_references_read_the_old_value_at_the_inner_corner(probe, wide):
    """The finding, as an assertion rather than a story.

    0.60 is not nowhere: it is where a real face's INNER corner is, and the
    population's median inner corner (centre x 2 - outer) is 0.60 to two
    places.  That is the domain error the re-placement fixed.

    The replication set spans four style classes rather than three cousins,
    and its inner corners run 0.58-0.63 -- so the tolerance here is the
    measured spread of the set the guard actually reads, and the assertion
    that carries the finding is the POPULATION line below.  The
    half-a-stroke-width ordering is asserted per role.
    """
    old_value = 0.60
    for face, inner in probe.EXPECTED["inner"].items():
        if face == "ours":
            continue
        centre = probe.EXPECTED["centre"][face]
        assert abs(inner - old_value) < 0.035, face
        assert centre < inner                        # half a stroke width down
    population_inner = (2 * wide.rows["five_shoulder_centre_v_over_ink_height"]["mean"]
                        - wide.rows["five_corner_v_over_ink_height"]["mean"])
    snapshot("population median inner corner", round(population_inner, 4),
             tol=1e-3)
    assert abs(population_inner - old_value) < 0.02


# ---------------------------------------------------------------------------
# the bowl's right extreme
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("genome", ["neutral-grotesque", "humanist",
                                    "demo-contrast"])
def test_fc_the_bowls_right_waypoint_is_its_centreline_extreme(genome, ledger):
    """The bowl passes through its `h: right` waypoint with an upright
    tangent, so that waypoint IS the centreline's right extreme, and its
    height is the population's skeleton reading of that extreme
    (`five_bowl_right_skeleton_v_over_ink_height`, 0.327; ink twin 0.335,
    sd 0.021) -- not a hand value riding above it.  At the 0.45 it was the
    bowl turned from its shoulder into the upright in 65 units and its inner
    edge closed to a near corner (largest curvature 9.8 / stem against the
    grotesque class's 0.73)."""
    from phene_type import api
    from phene_type.resolver.geometry import cubic_point

    glyph = api.resolve(load_corpus(), api.load_genome(genome),
                        seed=7).glyphs["five"]
    path = [cubic_point(cubic, step / 64.0)
            for segment in glyph.segments if segment.parent_edge == "bowl"
            for cubic in segment.centerline for step in range(65)]
    right = max(path, key=lambda p: p[0])
    cap = glyph.frame.cap_height
    row = ledger.rows["five_bowl_right_control"]
    assert row.derive == "row(five_bowl_right_skeleton_v_over_ink_height)"
    assert right[1] / cap == pytest.approx(float(row.value), abs=0.01)
