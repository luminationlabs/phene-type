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
from conftest import genome_path                            # noqa: E402

#: The frame's tolerance (ARCHITECTURE §7.3), and R7's own fixed-point slack:
#: a width lands on the 0.0001 em grid and the reach settles within a unit.
TOLERANCE = 2.0


def _draws(name: str, renderer: str) -> dict:
    """Per glyph with a width row: frame, body ink extent, drawn ink extent."""
    genome = api.load_genome(genome_path(name))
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
    return _draws("serif-slab", "serif")


@pytest.fixture(scope="module")
def transitional():
    return _draws("serif-transitional", "serif")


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
    genome = api.load_genome(genome_path("serif-slab"))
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
    genome = api.load_genome(genome_path("serif-slab"))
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
    genome = api.load_genome(genome_path("serif-slab"))
    assert "S@width" in genome.widths
    assert genome.widths["S@width"] != genome.widths["cap_upright"]
    glyph = api.resolve(api.load_corpus(), genome, glyphs=["S"]).glyphs["S"]
    width = glyph.frame.body_right - glyph.frame.body_left
    assert abs(width - genome.widths["S@width"] * 1000) < 0.01


@pytest.mark.parametrize("which, split", [
    ("neutral-grotesque", set()),
    ("humanist", {"C", "S", "r"}),
    ("serif-slab",
     {"R", "S", "T", "e", "four", "k", "r"}),
])
def test_which_members_leave_their_group(which, split):
    """The grotesque class draws every group alike and splits nothing."""
    assert _r8_keys(api.load_genome(genome_path(which))) == split


@pytest.mark.parametrize("which, renderer, style_class", [
    ("serif-slab", "serif", "serif"),
    ("humanist", "grotesque", "sans/humanist"),
    ("neutral-grotesque", "grotesque", "sans/grotesque"),
])
def test_every_member_of_a_derived_width_is_drawn_inside_its_class(
        which, renderer, style_class):
    """R8's consequence on the builds: no capital's drawn ink width, where
    the generator derives it, lies more than one class sd from its own row
    -- save where R7's body leaves a single row's reach in the mean."""
    draws = _draws(which, renderer)
    genome = api.load_genome(genome_path(which))
    corpus = api.load_corpus()
    name = which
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
    """The decision rule on the serif renderer's drawn ink, the five
    included: it drew 0.676 (slab) and 0.690 (transitional) against 0.620
    sd 0.053 while its drop carried a half slab reaching left past its
    frame; with that head plain (the serif renderer's rule 7, 2026-12-05)
    it draws 0.630 and 0.631.  The flag's slab still stands 19 units past
    the frame on the right, and R7's span clause does not read it as reach
    (the drop stands 14 units in from the frame's left)."""
    draws = slab if which == "serif-slab" else transitional
    genome = api.load_genome(genome_path(which))
    cap = genome.metrics["cap_height"]
    rows = gen.population()
    z = {}
    for glyph in ("E", "F", "five") + DIGITS:
        row = rows[gen.WIDTH_ROWS[glyph][0]]
        lo, hi = draws[glyph]["drawn"]
        z[glyph] = ((hi - lo) / cap - row.reading("serif")[0]) / row.sd_of(
            "serif")
    outside = {g: round(v, 2) for g, v in z.items() if abs(v) > 1.0}
    assert not outside, outside


# ---------------------------------------------------------------------------
# The a's width name on the serif drafts
# ---------------------------------------------------------------------------
#
# a, e, v, x and y share one width name (`width: like(a)`).  With no row for
# the a, the v or the x the name was held, on the slab at one body of 0.9532
# x-height for all five, and the serif renderer drew the slab reach on the
# v's, x's and y's open ends on top of it: 1.273 x-heights of ink against a
# class that draws them 1.05-1.10.  tools/measure_lc_width.py lands the three
# rows; the drafts derive the name under R1, R7 and R8.  With the diagonal
# ends' wings tools/measure_diagonal_reach.py reads (2026-12-05) the v's, x's
# and y's reach is one outer wing a side, and the a, v, x and y are drawn
# alike while the e leaves.

LC_NAME = ("a", "e", "v", "x", "y")


def test_a_member_the_source_states_draws_at_its_own_width():
    """The slab k: its name (`like(n)`) is held because it also holds the
    space, and serif-slab states `widths.k@width` from the slab faces' k
    row (k_ink_width_over_x_height, median 1.0988 x-heights) less what the
    serif renderer draws past its body.  The k draws within one serif-class
    sd of its row (1.1030, sd 0.0659) and the n keeps the name's body."""
    genome = api.load_genome(genome_path("serif-slab"))
    assert "k@width" in genome.widths
    xh = genome.metrics["x_height"]
    resolved = api.resolve(api.load_corpus(), genome,
                           glyphs=["k", "n"]).glyphs
    _, outlines = driver.render_glyphs(resolved, genome, renderer="serif")
    xs = [p[0] for c in outlines["k"] for seg in c for p in seg]
    row = gen.population()["k_ink_width_over_x_height"]
    z = ((max(xs) - min(xs)) / xh - row.reading("serif")[0]) \
        / row.sd_of("serif")
    assert abs(z) <= 1.0, z
    n = resolved["n"].frame
    assert abs((n.body_right - n.body_left) - genome.widths["n@width"]
               * 1000) < 0.01


@pytest.mark.parametrize("which", ["serif-slab", "serif-transitional"])
def test_the_m_names_members_draw_inside_their_class(which, slab,
                                                     transitional):
    """The m's width name (m, w; `width: like(m)`) derives on the drafts
    (tools/measure_lc_width.py lands both rows): each draws within one class
    sd of its own row and the w draws narrower than the m, as the class does
    (1.620 against 1.748 x-heights).  Held at one body the two drew alike,
    the m 1.40 class sd narrow on the slab."""
    draws = slab if which == "serif-slab" else transitional
    genome = api.load_genome(genome_path(which))
    xh = genome.metrics["x_height"]
    rows = gen.population()
    ink, z = {}, {}
    for glyph in ("m", "w"):
        row = rows[gen.WIDTH_ROWS[glyph][0]]
        lo, hi = draws[glyph]["drawn"]
        ink[glyph] = (hi - lo) / xh
        z[glyph] = round((ink[glyph] - row.reading("serif")[0])
                         / row.sd_of("serif"), 2)
    assert all(abs(v) <= 1.0 for v in z.values()), z
    assert ink["w"] < ink["m"], ink


@pytest.mark.parametrize("which", ["serif-slab", "serif-transitional"])
def test_the_a_names_members_draw_inside_their_class(which, slab,
                                                     transitional):
    """Each member's drawn ink within one class sd of its own row."""
    draws = slab if which == "serif-slab" else transitional
    genome = api.load_genome(genome_path(which))
    xh = genome.metrics["x_height"]
    rows = gen.population()
    z = {}
    for glyph in LC_NAME:
        row = rows[gen.WIDTH_ROWS[glyph][0]]
        lo, hi = draws[glyph]["drawn"]
        z[glyph] = round(((hi - lo) / xh - row.reading("serif")[0])
                         / row.sd_of("serif"), 2)
    assert all(abs(v) <= 1.0 for v in z.values()), z


@pytest.mark.parametrize("which", ["serif-slab", "serif-transitional"])
def test_the_a_names_members_draw_the_mean_of_their_rows(which, slab,
                                                         transitional):
    """R7 on the lowercase: the members the a's name still holds draw, on
    average, their rows' mean -- save a body's own ink past its frame (the
    y's tail at a narrow body), which R7 reads a slab's reach from, so that
    much of the overrun stays in the drawn width."""
    draws = slab if which == "serif-slab" else transitional
    genome = api.load_genome(genome_path(which))
    xh = genome.metrics["x_height"]
    rows = gen.population()
    members = [g for g in LC_NAME
               if g == "a" or f"{g}@width" not in genome.widths]
    assert {"a", "v", "x", "y"} <= set(members), members
    drawn = [draws[g]["drawn"][1] - draws[g]["drawn"][0] for g in members]
    wanted = [rows[gen.WIDTH_ROWS[g][0]].reading("serif")[0] * xh
              for g in members]
    overrun = sum(max(0.0, draws[g]["frame"].body_left - draws[g]["body"][0])
                  for g in members)
    gap = (sum(drawn) - sum(wanted) - overrun) / len(members)
    assert abs(gap) <= TOLERANCE, gap


def test_a_stroke_past_the_frame_counts_its_slab_as_reach(transitional):
    """R7's span clause reads the y's left side, where its tail stands a
    few units past the frame (the transitional's, 3 units at its body), and
    reads it against the frame (2026-12-06): the wings past the strokes'
    ink and the tail past the frame together are the v's two wings."""
    y, v = transitional["y"], transitional["v"]
    assert y["body"][0] < y["frame"].body_left - 1.0
    reach = lambda e: (e["body"][0] - e["drawn"][0]) + (e["drawn"][1]  # noqa: E731
                                                        - e["body"][1])
    past = y["frame"].body_left - y["body"][0]
    assert abs(reach(y) + past - reach(v)) <= TOLERANCE


@pytest.mark.parametrize("which", ["serif-slab", "serif-transitional"])
def test_a_terminal_past_the_frame_counts_as_reach(which, slab, transitional):
    """R7 reads a side the strokes span against the frame where their ink
    stands past it (2026-12-06).  The r's arm and the f's hook end in a
    teardrop whose disc both renderers draw past the frame; read against
    the strokes' ink alone it was body, and the slab draft drew the f 0.882
    and the r 0.838 x-heights of ink against the serif class's 0.7986 and
    0.7647.  Read as reach, the drawn ink lands on the row."""
    draws = slab if which == "serif-slab" else transitional
    genome = api.load_genome(genome_path(which))
    x_height = genome.metrics["x_height"]
    rows = gen.population()
    for glyph in ("f", "r"):
        entry = draws[glyph]
        assert entry["body"][1] > entry["frame"].body_right + 1.0
        lo, hi = entry["drawn"]
        row = rows[gen.WIDTH_ROWS[glyph][0]].reading("serif")[0]
        assert abs((hi - lo) - row * x_height) <= TOLERANCE, glyph
