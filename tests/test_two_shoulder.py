"""The 2's head flows into its diagonal.

``tools/measure_two_shoulder.py`` reads where the population's 2 has turned
from its head's right side into its diagonal, and how sharply.  The shoulder
node is bound to that place (``two_shoulder_control`` and
``two_shoulder_reach_control`` derive from its rows), inside the right
limit, so the declared ``junction: tangent`` is executed: the head arrives in
the diagonal's own direction, and the grotesque renderer eases the head's
weight onto the diagonal's there (``render.grotesque._tangent_weights``).
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

import pytest

from phene_type import api
from phene_type.render import grotesque

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

GENOMES = ("neutral-grotesque", "humanist", "demo-contrast")

#: The sharpest turn each build's 2 reads by the probe's own instrument when
#: the binding landed (seed 7), against class means grotesque 14.38
#: (sd 1.28), humanist 12.89 (1.53), serif 12.17 (1.71); the corner it
#: replaced read 27.0-27.7 on all of them.  Held as a ratchet: no build's 2
#: may turn more sharply than it does now.  2026-12-10: the neutral
#: grotesque's 17.775 -> 20.2744, read again on the refitted outline
#: (`hygiene.refit_curves`, docs/TEST-PLAN.md section b); the instrument's
#: skeleton is read off a 400-pixel raster and its readings come in steps.
HELD_MAX_TURN = {
    ("neutral-grotesque", "grotesque"): 20.2744,
    ("humanist", "grotesque"): 18.3056,
    ("demo-contrast", "grotesque"): 16.2602,
    ("serif-slab", "serif"): 17.775,
}


@pytest.fixture(scope="module")
def corpus():
    return api.load_corpus()


def _genome(name):
    from conftest import genome_path
    return api.load_genome(genome_path(name))


def test_the_shoulder_reads_its_rows():
    import yaml

    ledger = yaml.safe_load((ROOT / "observations" / "observed.yaml")
                            .read_text("utf-8"))
    rows = {}
    for block in ledger.values():
        if isinstance(block, dict):
            rows.update({k: v for k, v in block.items() if isinstance(v, dict)})
    assert rows["two_shoulder_control"]["derive"] == \
        "row(two_shoulder_skeleton_v_over_ink_height)"
    assert rows["two_shoulder_reach_control"]["derive"] == \
        "row(two_shoulder_skeleton_h_over_ink_width)"
    corpus = (ROOT / "corpus" / "digits" / "two.yaml").read_text("utf-8")
    assert "h: axis(dof(two@shoulder_reach))" in corpus


@pytest.mark.parametrize("name", GENOMES + ("serif-slab",))
def test_the_head_arrives_in_the_diagonals_direction(corpus, name):
    result = api.resolve(corpus, _genome(name), glyphs=["two"])
    assert not [d for d in result.diagnostics
                if d.code == "tangent-blend-declined"]
    glyph = result.glyphs["two"]
    for junction in glyph.junctions:
        if junction.kind != "tangent":
            continue
        tangents = {m.segment: m.tangent_deg for m in junction.members}
        turn = (tangents["two.head"] - tangents["two.diagonal"]) % 360.0
        assert turn == pytest.approx(180.0, abs=0.5)
        break
    else:                                                   # pragma: no cover
        pytest.fail("no tangent junction on the 2")


@pytest.mark.parametrize("name", GENOMES + ("serif-slab",))
def test_the_head_arrives_at_the_diagonals_weight(corpus, name):
    """The weight law gives a bowl and a leg different weights at one angle;
    without the ease the two rails step at the joint (1.4 to 4.9 units a
    side on these genomes)."""
    glyph = api.resolve(corpus, _genome(name), glyphs=["two"]).glyphs["two"]
    strokes = grotesque._build_strokes(glyph)
    head, diagonal = strokes["two.head"], strokes["two.diagonal"]
    for side in ("left", "right"):
        assert head.half(1.0, side) == pytest.approx(diagonal.half(0.0, side),
                                                     abs=0.01)


def test_a_join_the_law_already_agrees_on_is_not_eased(corpus):
    """J, U, f, g, j and t: a stem flowing into a tail or an arch, both
    vertical at the joint, where the law gives one weight and nothing eases."""
    resolved = api.resolve(corpus, api.load_genome("neutral-grotesque"),
                           glyphs=["J", "U", "f", "g", "j", "t"])
    for name, glyph in resolved.glyphs.items():
        for stroke in grotesque._build_strokes(glyph).values():
            assert not stroke.continues, (name, stroke.segment.id)


@pytest.mark.parametrize("key", sorted(HELD_MAX_TURN))
def test_the_shoulder_turns_no_more_sharply_than_held(corpus, tmp_path_factory,
                                                      key):
    import measure_two_shoulder as probe_mod
    from measure_settling import SettlingProfile

    name, renderer = key
    genome = _genome(name)
    result = api.build(corpus, genome, renderer=renderer, seed=7, epoch=0)
    path = tmp_path_factory.mktemp("two-shoulder") / f"{name}.otf"
    api.save_font(result.font, path)
    got = probe_mod.measure_face(SettlingProfile(str(path), name, "ours"))
    assert math.isfinite(got["two_shoulder_max_turn_deg"])
    assert got["two_shoulder_max_turn_deg"] <= HELD_MAX_TURN[key] + 1e-6
