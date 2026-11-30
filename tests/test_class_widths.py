"""A width is the glyph's body, read from what its class measures.

``tools/generate_genomes.py`` rule R7: a width dial is the BODY -- the box the
strokes' nominal ink spans (DESCRIPTION-SPEC §1) -- and an ink-width row
measures the body plus whatever ink a renderer draws past it.  The serif
renderer draws slabs past a stem's foot and head, so a serif genome whose
widths were its class's ink rows drew every slab-bearing capital a slab
wider than its class (H 1.127 cap against the class's 1.030, A 1.201 against
1.015), and the group means carried that reach into letters with no slab at
their sides.  R7 reads each member's row less the ink the genome's own
renderer draws past that glyph's body, so the drawn ink lands on the row.

What is pinned here is the rule's consequence, read on the builds: for every
width the generator derives, the mean of the members' DRAWN ink widths is
the mean of their class rows, to the frame's tolerance; a renderer that draws
nothing past the body (the grotesque shipped builds) subtracts nothing.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

from phene_type import api
from phene_type.build import driver

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import generate_genomes as gen                              # noqa: E402

#: The frame's tolerance (ARCHITECTURE §7.3), and R7's own fixed-point slack:
#: a width lands on the 0.0001 em grid and the reach settles within a unit.
TOLERANCE = 2.0


def _draws(genome_path: str, renderer: str) -> dict:
    """Per glyph with a width row: frame, body ink extent, drawn ink extent."""
    genome = api.load_genome(genome_path)
    rows = gen.population()
    names = sorted(g for g, (row, _base) in gen.WIDTH_ROWS.items()
                   if row in rows)
    resolved = api.resolve(api.load_corpus(), genome, glyphs=names).glyphs

    def extents(engine):
        _, outlines = driver.render_glyphs(resolved, genome, renderer=engine)
        out = {}
        for name, contours in outlines.items():
            xs = [p[0] for c in contours for seg in c for p in seg]
            if xs:
                out[name] = (min(xs), max(xs))
        return out

    body, drawn = extents("grotesque"), extents(renderer)
    return {name: dict(frame=resolved[name].frame, body=body[name],
                       drawn=drawn[name])
            for name in sorted(set(body) & set(drawn))}


def _source(name: str) -> "gen.Source":
    return next(s for s in gen.sources() if s.name == name)


@pytest.fixture(scope="module")
def slab():
    return _draws("genomes/draft/serif-slab.yaml", "serif")


@pytest.fixture(scope="module")
def transitional():
    return _draws("genomes/draft/serif-transitional.yaml", "serif")


def _spans(entry) -> bool:
    frame = entry["frame"]
    return (abs(entry["body"][0] - frame.body_left) <= 1.0
            and abs(entry["body"][1] - frame.body_right) <= 1.0)


def _derived_groups(source: "gen.Source", draws: dict) -> dict:
    """{width key: [glyph, ...]} over the glyphs whose width R1 derives."""
    genome = api.load_genome(str(source.target))
    corpus = api.load_corpus()
    out: dict[str, list[str]] = {}
    for name in draws:
        letter = corpus.characters[name]
        own = f"{name}@width"
        key = own if own in genome.widths else letter.width_key_of(
            letter.default)
        if f"widths.{key}" in source.overrides:
            continue                       # held: an authored value
        out.setdefault(key, []).append(name)
    return out


@pytest.mark.parametrize("which", ["serif-slab", "serif-transitional"])
def test_every_derived_width_draws_its_class_ink_rows(which, slab,
                                                      transitional):
    """R7: the drawn ink of a derived width's members averages their rows."""
    draws = slab if which == "serif-slab" else transitional
    source = _source(which)
    rows = gen.population()
    genome = api.load_genome(str(source.target))
    cap = genome.metrics["cap_height"]
    checked, bad = 0, []
    for key, glyphs in sorted(_derived_groups(source, draws).items()):
        spanning = [g for g in glyphs if _spans(draws[g])]
        if len(spanning) != len(glyphs):
            continue                       # the I: see the next test
        seen, drawn, wanted = set(), [], []
        for g in spanning:
            row, base = gen.WIDTH_ROWS[g]
            if row in seen or base != "cap_height":
                continue
            seen.add(row)
            lo, hi = draws[g]["drawn"]
            drawn.append(hi - lo)
            wanted.append(rows[row].reading(source.style_class)[0] * cap)
        if not drawn:
            continue
        checked += 1
        gap = sum(drawn) / len(drawn) - sum(wanted) / len(wanted)
        if abs(gap) > TOLERANCE:
            bad.append((key, round(gap, 1)))
    assert checked >= 8, checked
    assert not bad, bad


def test_a_stem_centred_in_its_frame_reads_its_row_as_it_stands(slab):
    """The I's one stem stands centred; its frame already holds its slabs.

    R7 corrects only a side the strokes span, so the I's width is its row
    times the cap height, untouched -- were it corrected, the slabs would
    not move with the frame and the reach would never settle.
    """
    entry = slab["I"]
    assert not _spans(entry)
    genome = api.load_genome("genomes/draft/serif-slab.yaml")
    row = gen.population()["I_ink_width_over_cap_height"]
    want = row.reading("serif")[0] * genome.metrics["cap_height"]
    got = entry["frame"].body_right - entry["frame"].body_left
    assert abs(got - want) < 0.1


@pytest.mark.parametrize("which", ["neutral-grotesque", "humanist"])
def test_the_grotesque_body_draws_nothing_past_its_frame(which):
    """Why R7 subtracts nothing on the shipped builds: there is nothing past."""
    draws = _draws(which, "grotesque")
    past = {name: (round(e["frame"].body_left - e["drawn"][0], 1),
                   round(e["drawn"][1] - e["frame"].body_right, 1))
            for name, e in draws.items()
            if e["frame"].body_left - e["drawn"][0] > 1.0
            or e["drawn"][1] - e["frame"].body_right > 1.0}
    assert not past, past


def test_the_slab_reach_is_what_the_serif_renderer_draws_past_the_body(slab):
    """R7's reading, read back: H loses its two slabs, S and O lose nothing."""
    reach = {name: (e["body"][0] - e["drawn"][0])
             + (e["drawn"][1] - e["body"][1]) for name, e in slab.items()}
    genome = api.load_genome("genomes/draft/serif-slab.yaml")
    stem = genome.weights["cap_stem"]
    # the two-sided cap head's reach, 0.92 cap stems each side (serif.DEFAULTS)
    assert abs(reach["H"] - 2 * 0.92 * stem) < 2.0
    assert abs(reach["S"]) <= 1.0 and abs(reach["O"]) <= 1.0


# ---------------------------------------------------------------------------
# R8: a width name holds only what its class draws alike
# ---------------------------------------------------------------------------
#
# ``cap_upright`` groups H R S T U Z, and on the grotesque class they ARE one
# width (class means 0.747-0.777 of cap, every member within a fifth of its
# own sd of the group's mean).  On the serif class they are not: the S is a
# narrow letter there (0.667 sd 0.055) and the group's body mean, 0.763, sat
# 1.7 of the S's sd wide of it.  R8 lets a member leave a group whose class
# mean would not honour it -- the probes' own decision rule, within one class
# sd -- and take its own reading under ``<glyph>@width``, which the resolver
# reads before the group's name.  The corpus keeps its group.

def _r8_keys(genome) -> set[str]:
    corpus = api.load_corpus()
    out = set()
    for name, letter in corpus.characters.items():
        try:
            key = letter.width_key_of(letter.default)
        except Exception:
            continue
        if f"{name}@width" in genome.widths and key != f"{name}@width":
            out.add(name)
    return out


def test_the_resolver_reads_a_glyphs_own_width_before_its_group():
    genome = api.load_genome("genomes/draft/serif-slab.yaml")
    assert "S@width" in genome.widths
    assert genome.widths["S@width"] != genome.widths["cap_upright"]
    glyph = api.resolve(api.load_corpus(), genome, glyphs=["S"]).glyphs["S"]
    width = glyph.frame.body_right - glyph.frame.body_left
    assert abs(width - genome.widths["S@width"] * 1000) < 0.01


@pytest.mark.parametrize("which, split", [
    ("neutral-grotesque", set()),
    ("humanist", {"C", "S", "r"}),
    ("genomes/draft/serif-slab.yaml",
     {"C", "G", "R", "S", "T", "Y", "four", "r"}),
])
def test_which_members_leave_their_group(which, split):
    """The grotesque class draws every group alike and splits nothing."""
    assert _r8_keys(api.load_genome(which)) == split


@pytest.mark.parametrize("which, renderer, style_class", [
    ("genomes/draft/serif-slab.yaml", "serif", "serif"),
    ("humanist", "grotesque", "sans/humanist"),
    ("neutral-grotesque", "grotesque", "sans/grotesque"),
])
def test_every_member_of_a_derived_width_is_drawn_inside_its_class(
        which, renderer, style_class):
    """R8's consequence on the builds: no capital's drawn ink width, where
    the generator derives it, lies more than one class sd from its own row
    -- save where R7's body leaves a single row's reach in the mean."""
    draws = _draws(which, renderer)
    genome = api.load_genome(which)
    corpus = api.load_corpus()
    name = Path(which).stem
    source = _source(name)
    rows = gen.population()
    cap = genome.metrics["cap_height"]
    outside = {}
    for glyph, entry in draws.items():
        row, base = gen.WIDTH_ROWS[glyph]
        if base != "cap_height" or not _spans(entry):
            continue
        letter = corpus.characters[glyph]
        own = f"{glyph}@width"
        key = own if own in genome.widths else letter.width_key_of(
            letter.default)
        if f"widths.{key}" in source.overrides:
            continue
        mean = rows[row].reading(style_class)[0]
        sd = rows[row].sd_of(style_class)
        lo, hi = entry["drawn"]
        z = ((hi - lo) / cap - mean) / sd
        if abs(z) > 1.0 + 0.05:
            outside[glyph] = round(z, 2)
    assert not outside, outside


# ---------------------------------------------------------------------------
# E's width name and its nine digit members
# ---------------------------------------------------------------------------
#
# Nine digits share E's width (`width: like(E)`).  With no digit row the
# name was held, on the serif drafts at the grotesque class's E, and the
# serif E and F drew their arms' slab reach on top of it (slab E 0.888 of
# cap against 0.791 sd 0.057, F 0.888 against 0.743 sd 0.056) and every
# digit at 0.767 (the 2 against 0.646 sd 0.045).  tools/measure_digit_width.py
# lands the digits' rows, the drafts derive the name under R1, R7 and R8,
# and the 4 -- drawn wider than the rest by every class -- leaves it.

DIGITS = ("zero", "two", "three", "four", "six", "seven", "eight", "nine")


@pytest.mark.parametrize("which", ["serif-slab", "serif-transitional"])
def test_e_f_and_the_digits_are_drawn_inside_their_class(which, slab,
                                                         transitional):
    """The decision rule on the serif renderer's drawn ink.  The five is
    the one exception, and it is R7's span clause: its stem stands 14 units
    in from its frame's left (slab), so the slab the serif renderer draws on
    its flag past the frame is not read as reach, and the five draws 0.676
    (slab) and 0.690 (transitional) against 0.620 sd 0.053 -- 1.1 and 1.3 sd
    wide, where the held width drew it 2.7 sd wide.  Held as a ratchet."""
    draws = slab if which == "serif-slab" else transitional
    genome = api.load_genome(f"genomes/draft/{which}.yaml")
    cap = genome.metrics["cap_height"]
    rows = gen.population()
    z = {}
    for glyph in ("E", "F") + DIGITS + ("five",):
        row = rows[gen.WIDTH_ROWS[glyph][0]]
        lo, hi = draws[glyph]["drawn"]
        z[glyph] = ((hi - lo) / cap - row.reading("serif")[0]) / row.sd_of(
            "serif")
    assert z.pop("five") <= 1.35
    outside = {g: round(v, 2) for g, v in z.items() if abs(v) > 1.0}
    assert not outside, outside
