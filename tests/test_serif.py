"""The serif renderer, its placement rule, and its blast radius.

Three things are gated here.

1. **The anti-escape-hatch rule** (ARCHITECTURE §7.3): the serif renderer
   carries no per-letter special case.  Grepped, not asserted in prose.
2. **The placement rule is what it is declared to be** -- the census of which
   features take a serif, pinned glyph by glyph so that a change to
   :data:`~phene_type.render.serif.SERIF_ROLES` or to the junction rule shows up
   as a diff and not as a silently different face.
3. **Zero impact on the shipped five.**  The serif renderer reuses grotesque's
   own stroke machinery, so the reuse has to be proved refactor-safe: every
   shipped genome's outlines are compared charstring by charstring against a
   grotesque build, and the whole registry is checked for the new name.
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

from phene_type import api
from phene_type.build.driver import inject_renderer_params
from phene_type.render import serif as serif_module

from conftest import genome_path

ROOT = Path(__file__).resolve().parents[1]
SERIF_GENOMES = ("serif-slab", "serif-transitional")


@pytest.fixture(scope="module")
def corpus():
    return api.load_corpus()


def _resolved(corpus, genome_name):
    genome = api.load_genome(genome_path(genome_name))
    result = api.resolve(corpus, genome, seed=7)
    return genome, result


# ---------------------------------------------------------------------------
# 1 -- no per-letter special case
# ---------------------------------------------------------------------------

def test_serif_names_no_letter_anywhere_in_its_logic():
    """The renderer's code may not test a glyph name.

    The prose half of the rule is easy to keep; the code half is what this
    checks.  Letters appear in the module's *documentation* -- naming which
    letters a rule was measured against is the whole point of the record -- so
    the grep is over executable lines only, with docstrings and comments
    stripped.
    """
    source = (ROOT / "src" / "phene_type" / "render" / "serif.py").read_text("utf-8")
    body: list[str] = []
    in_doc = False
    for line in source.splitlines():
        stripped = line.strip()
        if in_doc:
            if '"""' in stripped:
                in_doc = False
            continue
        if stripped.startswith(('"""', 'r"""')):
            if stripped.count('"""') == 1:
                in_doc = True
            continue
        if stripped.startswith("#"):
            continue
        body.append(line.split("#", 1)[0])
    code = "\n".join(body)
    # a glyph name would have to reach the code as a string literal compared
    # against ``glyph.name``; there is no other door.
    assert "glyph.name" not in code.replace("name=glyph.name", ""), \
        "the renderer reads glyph.name outside the RenderedGlyph it returns"
    for literal in re.findall(r"""["']([A-Za-z]{1,2})["']""", code):
        assert literal in ("left", "right", "start", "end", "u", "v"), \
            f"suspicious short string literal {literal!r} in the serif renderer"


def test_serif_reads_only_features_the_contract_names():
    """Every decision reads a role, a cut reference, a stop or a metric line.

    ``member.stop`` is on this list and ``junction.kind`` is not: the device
    would otherwise be reading the junction TAXONOMY to recover a fact the
    language states outright.
    """
    source = (ROOT / "src" / "phene_type" / "render" / "serif.py").read_text("utf-8")
    for feature in ("segment.role", "shear_reference", "member.stop",
                    "frame.baseline", "frame.cap_height", "frame.ascender"):
        assert feature in source, feature
    assert "junction.kind" not in source, (
        "the device no longer reads the junction taxonomy to find a stop")


# ---------------------------------------------------------------------------
# 2 -- the placement rule, pinned
# ---------------------------------------------------------------------------

#: glyph -> how many serifs the rule draws on it, at the shipped dials: 115
#: over the corpus, on 181 terminals and 17 corner junctions.  Pinned so that
#: the published census and the renderer cannot drift apart.  Every zero is a
#: letter a serif face finishes with a ball, a beak or a plain cut, and is a
#: statement about what this renderer does NOT implement.
EXPECTED_SERIFS = {
    "A": 2, "B": 2, "C": 0, "D": 2, "E": 5, "F": 4, "G": 1, "H": 4, "I": 2,
    "J": 1, "K": 4, "L": 3, "M": 4, "N": 4, "O": 0, "P": 2, "Q": 0, "R": 3,
    "S": 0, "T": 3, "U": 2, "V": 2, "W": 2, "X": 4, "Y": 3, "Z": 2,
    # `a` draws none, by the arriving-rail cut.
    # Its stem foot is the one site in the corpus with a stroke arriving on
    # BOTH sides -- the bowl closing onto the stem from the left, the spur
    # leaving it to the right -- so both wings stop at a rail, nothing is
    # left to draw, and `_MIN_REACH` declines the slab.  A serif `a` finishes
    # its foot with that spur and not with a slab.
    "a": 0, "b": 2, "c": 0, "d": 2, "e": 0, "f": 1, "g": 0, "h": 3, "i": 2,
    "j": 1, "k": 4, "l": 2, "m": 4, "n": 3, "o": 0, "p": 2, "q": 1, "r": 2,
    "s": 0, "t": 0, "u": 3, "v": 2, "w": 2, "x": 4, "y": 2, "z": 2,
    "zero": 0, "one": 1, "two": 1, "three": 0, "four": 1, "five": 1,
    "six": 0, "seven": 1, "eight": 0, "nine": 0,
    "apostrophe": 0, "colon": 0, "comma": 0, "emdash": 0, "endash": 0,
    "exclam": 0, "hyphen": 0, "parenleft": 0, "parenright": 0, "period": 0,
    "question": 0, "quotedblleft": 0, "quotedblright": 0, "quoteleft": 0,
    "quoteright": 0, "semicolon": 0,
}


def test_serif_placement_census_is_what_the_record_says(corpus):
    genome, resolved = _resolved(corpus, "serif-transitional")
    counts = {}
    for name, glyph in resolved.glyphs.items():
        with_params = inject_renderer_params(glyph, genome, "serif")
        counts[name] = len(serif_module.serif_contours(with_params))
    for name, expected in EXPECTED_SERIFS.items():
        assert counts[name] == expected, (name, counts[name], expected)


def test_serif_draws_nothing_on_a_bowl_or_a_tail_terminal(corpus):
    """The excluded roles are excluded, checked against the resolved corpus."""
    genome, resolved = _resolved(corpus, "serif-transitional")
    for name in ("o", "c", "e", "s", "O", "C", "S", "comma", "period",
                 "question", "parenleft", "hyphen", "quoteright"):
        glyph = inject_renderer_params(resolved.glyphs[name], genome, "serif")
        assert serif_module.serif_contours(glyph) == (), name


def test_serif_refuses_a_perpendicular_cut(corpus):
    """A terminal cut perpendicular has no plane for a serif to sit on.

    A serif lies on the terminal's OWN resolved cut plane, and a perpendicular
    cut has no frame-relative plane to lie on, so the renderer draws no
    TERMINAL serif there rather than inventing one.  The corner-junction door
    is independent: those serifs are placed on a metric line and never read a
    cut reference.

    The humanist genome is the fixture because it exercises BOTH branches at
    once: it cuts square at the seven roles the population measured square and
    keeps its oblique at the rest, where a genome that cut every terminal
    perpendicular would only ever hit one branch (17 serifs, all corner ones).
    The claim is per terminal: a terminal whose resolved ``shear_reference``
    is ``perpendicular`` gets no serif, and only a cardinal one can.
    """
    genome = api.load_genome("humanist")
    resolved = api.resolve(corpus, genome, seed=7)
    total = 0
    junctions = 0
    perpendicular = 0
    cardinal_on_a_serif_role = 0
    for glyph in resolved.glyphs.values():
        with_params = inject_renderer_params(glyph, genome, "serif")
        total += len(serif_module.serif_contours(with_params))
        junctions += len(serif_module._junction_serifs(
            with_params, __import__(
                "phene_type.render.grotesque", fromlist=["x"]
            )._build_strokes(with_params)))
        roles = {segment.id: segment.role for segment in glyph.segments}
        for terminal in glyph.terminals:
            if terminal.shear_reference == "perpendicular":
                perpendicular += 1
            elif roles.get(terminal.segment) in serif_module.SERIF_ROLES:
                cardinal_on_a_serif_role += 1
    # the genome still cuts perpendicular wherever a stroke ends a CURVE, and
    # not one of those terminals grows a serif...
    # 43 -> 45 with Phase 8 batch 3: the tilde's spine is a curve and its two
    # free ends are cut perpendicular like every other curve terminal here.
    # 45 -> 49 with batch 4: the two braces' four spine ends, the same way.
    # 49 -> 51 with batch 6: the dollar sign's body is the s's spine, welded
    # in, and its two ends are cut perpendicular as the s's are.
    # 51 -> 52: the at sign's sweep ends on a curve too.
    # 52 -> 53: the ampersand's arm is the free end of the bowl's arc; its
    # other free end, the leg's tip, ends a LINE and is cut as one.
    assert perpendicular == 53
    # ...while the cardinal terminals on a role a serif can sit on are what
    # the terminal door opens for, on top of the corner serifs: 17 -> 15
    # once a head shared from the left takes none (the one, the four); 15 ->
    # 14 once a stem hanging from its head's sharer takes none (the five)
    assert junctions == 14
    assert cardinal_on_a_serif_role > 0
    # 114 -> 118 with Phase 8 batch 3: the humanist genome slabs the arms of
    # `<` and `>`, two apiece; `+`, `=` and `~` grow none, and neither did
    # `^` while its feet stood a rail's reach short of their row.
    # 118 -> 120 once the measured ink pass read the cut face at a terminal:
    # the caret's feet moved 60 units up onto their row and their vertical
    # faces now take the slab the door was already open for.
    # 120 -> 124 with batch 4: the square bracket's two arms are slabbed at
    # their free ends, two apiece; the brace's spine ends are cut
    # perpendicular and take none.
    # 124 -> 125 with batch 5: the percent sign's diagonal, at its top.
    # 125 -> 119: a diagonal arm's vertical-cut slab sits only where its face
    # reaches a metric line, so `<`, `>` and `^` lose two apiece.
    # 119 -> 118: the arriving-rail cut reaches the heads, and `q`'s wedge,
    # which reached left over its own bowl, has nothing left to draw.
    # 118 -> 115: the slab-site census -- the seven's foot, the percent
    # sign's diagonal top and G's jaw bar end (the humanist's brackets were
    # already plain: their arm ends are cut perpendicular).
    # 115 -> 113: the one's and the four's shared heads (rule 7).
    # 113 -> 112: the five's drop, hanging from its flag (rule 7).
    assert total == 112 > junctions


def test_a_foot_serif_wing_stops_at_an_arriving_stroke(corpus):
    """The arriving-rail cut, both ways.

    A foot slab reaches both ways from its stroke **unless another of the
    letter's own strokes comes down onto the same metric line under the wing**,
    and then that wing stops at the arriving stroke's rail.  The rule is keyed
    to the feature and to nothing else, so the test has to show both halves or
    it would pass on a renderer that simply drew shorter wings everywhere:

    * the humanist ``u`` -- the case that forced the rule -- encloses no
      region.  Without the cut its right stem's foot slab reaches 76 units
      into the arch and its bracket crosses the arch's inner rail twice,
      leaving a
      284.9 unit^2 lens that hygiene's pass 6 reports as a counter the resolved
      glyph does not declare;
    * ``i`` and ``I`` -- stems with nothing arriving anywhere near their feet
      -- keep their full measured reach on **both** sides, ``foot_reach`` stems
      each way, so the rule cannot be passing by shortening every wing.
    """
    from phene_type import hygiene
    from phene_type.render import grotesque

    genome = api.load_genome("humanist")
    resolved = api.resolve(corpus, genome, seed=7)

    # ...the cut fires where a stroke arrives
    contours = serif_module.render(
        inject_renderer_params(resolved.glyphs["u"], genome, "serif")).contours
    assert hygiene.count_enclosed_regions(contours) == 0
    assert hygiene.closed_counter_count(resolved.glyphs["u"]) == 0

    # ...and nowhere else: a free foot slab is still symmetric and full width
    checked = 0
    for name in ("i", "I"):
        glyph = inject_renderer_params(resolved.glyphs[name], genome, "serif")
        stem = float(glyph.style.stem_width)
        reach = serif_module._number(glyph, "foot_reach") * stem
        depth = (serif_module._number(glyph, "foot_plateau")
                 + serif_module._number(glyph, "foot_bracket")) * stem
        strokes = grotesque._build_strokes(glyph)
        for terminal in glyph.terminals:
            stroke = strokes.get(terminal.segment)
            if stroke is None or terminal.shear_reference != "horizontal":
                continue
            site = serif_module._site(stroke, terminal.which_end == "end",
                                      terminal)
            if site is None or serif_module._line_at(
                    glyph.frame, site.node[1]) != "baseline":
                continue
            probe = serif_module._arrivals(strokes, terminal.segment)
            cut = serif_module._cut_at_an_arriving_rail(
                site, reach, reach,
                probe(site.node[1], site.node[1] + site.into[1] * depth))
            assert cut == (reach, reach), (name, terminal.id, cut)
            checked += 1
    assert checked == 2, checked


def _ink_points(contours):
    return [point for contour in contours for segment in contour
            for point in segment]


def test_a_head_serif_wing_stops_at_an_arriving_stroke(corpus):
    """The arriving-rail cut holds at a head as at a foot, both ways.

    A cap-line stem head is a two-sided slab **unless another of the
    letter's own strokes arrives at that head**, and then the wing on that
    side stops at the arriving stroke's rail.  Measured over the population
    (the serif class, 32 faces, the scratch census the commit reports): where
    a diagonal arrives at a cap-height stem top from the left, the ink of
    the top band starts INSIDE the stem's left flank -- serif-class median
    -0.35 stems, slab -0.51 -- and no wing reaches out over the diagonal;
    where nothing arrives, the cap head reaches 0.90 stems each way.

    Both halves are shown, so the rule cannot pass by shortening every wing:
    the digit four's top band now starts no further left than its stem's
    flank (it was a full slab, 0.92 stems past it), and ``I``'s head keeps
    ``cap_head_reach`` on both sides.
    """
    from phene_type.render import grotesque

    genome = api.load_genome(genome_path("serif-slab"))
    resolved = api.resolve(corpus, genome, seed=7)

    glyph = inject_renderer_params(resolved.glyphs["four"], genome, "serif")
    stroke = grotesque._build_strokes(glyph)["four.stem#0"]
    flank = stroke.centre(0.0)[0] - max(stroke.half(0.0, "left"),
                                        stroke.half(0.0, "right"))
    stem = float(glyph.style.stem_width)
    cap = glyph.frame.cap_height
    rendered = serif_module.render(glyph).contours
    top_band = [x for x, y in _ink_points(rendered) if y >= cap - 0.3 * stem]
    assert min(top_band) >= flank - 1.0, (min(top_band), flank)

    glyph = inject_renderer_params(resolved.glyphs["I"], genome, "serif")
    reach = serif_module._number(glyph, "cap_head_reach") * stem
    strokes = grotesque._build_strokes(glyph)
    stroke = strokes["I.stem"]
    left = stroke.centre(0.5)[0] - stroke.half(0.5, "right")
    right = stroke.centre(0.5)[0] + stroke.half(0.5, "left")
    rendered = serif_module.render(glyph).contours
    top_band = [x for x, y in _ink_points(rendered) if y >= cap - 0.3 * stem]
    assert min(top_band) == pytest.approx(min(left, right) - reach, abs=1.0)
    assert max(top_band) == pytest.approx(max(left, right) + reach, abs=1.0)


@pytest.fixture(scope="module")
def slab_sites_on_the_draft(tmp_path_factory, corpus):
    """The serif-slab build, read with the population's own slab-site
    instrument (``tools/measure_slab_sites.py``)."""
    import sys
    sys.path.insert(0, str(ROOT / "tools"))
    import measure_slab_sites as probe_mod
    import measure_wide as mw

    genome = api.load_genome(genome_path("serif-slab"))
    result = api.build(corpus, genome, renderer="serif", seed=7, epoch=0)
    path = tmp_path_factory.mktemp("slab-sites") / "serif-slab.otf"
    api.save_font(result.font, path)
    profile = mw.WideProfile(str(path), "ours", "serif", None)
    return probe_mod, probe_mod.measure_face(profile), profile


@pytest.mark.parametrize("measure", [
    "n_left_foot_flare_over_lc_stem", "H_left_foot_flare_over_cap_stem",
    "A_left_foot_flare_over_cap_stem", "E_top_arm_end_flare_over_cap_stem",
    "N_left_head_far_wing_over_cap_stem"])
def test_the_slab_sites_the_class_slabs_are_slabbed(slab_sites_on_the_draft,
                                                    measure):
    """The census's controls: where 34 of 34 serif faces slab, so do we."""
    probe_mod, reading, _ = slab_sites_on_the_draft
    assert reading[measure] >= probe_mod.SLAB, (measure, reading.get(measure))


@pytest.mark.parametrize("measure", [
    "seven_foot_flare_over_cap_stem", "slash_foot_flare_over_cap_stem",
    "slash_top_flare_over_cap_stem", "backslash_foot_flare_over_cap_stem",
    "backslash_top_flare_over_cap_stem",
    "percent_diagonal_top_flare_over_cap_stem",
    "bracketleft_arm_end_flare_over_cap_stem",
    "one_head_far_wing_over_cap_stem", "four_head_far_wing_over_cap_stem"])
def test_the_slab_sites_the_class_leaves_plain_are_plain(
        slab_sites_on_the_draft, measure):
    """Where the serif class's median flare is under 0.15 stems (the seven's
    foot, a lone diagonal's ends, the percent sign's diagonal top, a
    delimiter's arm end, the free right wing of a head the one's flag and
    the four's diagonal share from the left), the draft's reads under it
    too.  Under the old admission the seven read 1.80, the percent 1.84 and
    the bracket 1.21."""
    probe_mod, reading, _ = slab_sites_on_the_draft
    assert reading[measure] < probe_mod.NONE, (measure, reading.get(measure))


@pytest.mark.parametrize("glyph, at, slabbed", [
    ("E", 0.25, True), ("F", 0.25, True), ("B", 0.25, True),
    ("five", 0.70, False)])
def test_a_shared_head_is_slabbed_only_on_a_stem_standing_on_a_line(
        slab_sites_on_the_draft, glyph, at, slabbed):
    """Rule 7's second clause, read with the census's own far-wing reading
    (``measure_slab_sites.head_far_wing``, left side, in cap stems).  A stem
    a stroke leaves to the right and that stands on the baseline too keeps
    its left wing (serif class medians E 0.928, F 0.913, B 0.926; 36 of 36
    faces over the bar); the five's drop, which ends off every line where
    its bowl leaves it, takes none (median -0.102; 0 of 34)."""
    probe_mod, _, profile = slab_sites_on_the_draft
    char = {"five": "5"}.get(glyph, glyph)
    wing = probe_mod.head_far_wing(profile.g(char), profile.cap_stem,
                                   at * profile.cap, "left")
    if slabbed:
        assert wing >= probe_mod.SLAB, (glyph, wing)
    else:
        assert wing < probe_mod.NONE, (glyph, wing)


def test_a_diagonals_wings_read_back_as_the_rows_the_draft_cites(
        tmp_path_factory, corpus):
    """Rule 8, read with the population's own instrument
    (``tools/measure_diagonal_reach.py``) on the serif-slab build: each of
    the four rows reads within 0.05 stems of the dial the draft sets from
    it.  Before the rule the build read 0.91 / 0.93 lowercase and 0.91 /
    0.92 cap, the cap head's reach on both wings, against a slab subclass
    drawing 1.14 / 0.31 and 1.32 / 0.47."""
    import sys
    sys.path.insert(0, str(ROOT / "tools"))
    import measure_diagonal_reach as probe_mod
    import measure_wide as mw

    genome = api.load_genome(genome_path("serif-slab"))
    result = api.build(corpus, genome, renderer="serif", seed=7, epoch=0)
    path = tmp_path_factory.mktemp("diagonal-reach") / "serif-slab.otf"
    api.save_font(result.font, path)
    reading = probe_mod.measure_face(mw.WideProfile(str(path), "ours", "serif",
                                                    None))
    params = genome.renderer_params["serif"]
    dial = {"lc_diagonal_end_inner_reach_over_lc_stem": "diagonal_reach_inner",
            "lc_diagonal_end_outer_reach_over_lc_stem": "diagonal_reach_outer",
            "cap_diagonal_end_inner_reach_over_cap_stem":
                "cap_diagonal_reach_inner",
            "cap_diagonal_end_outer_reach_over_cap_stem":
                "cap_diagonal_reach_outer",
            # a limb off a curve (the R's leg) draws no inner wing
            "R_leg_foot_inner_reach_over_cap_stem": "curve_limb_reach_inner"}
    off = {row: (round(reading[row], 3), params[key])
           for row, key in dial.items()
           if abs(reading[row] - float(params[key])) > 0.05}
    assert not off, off


@pytest.mark.parametrize("glyph", ["B", "D", "P", "R", "E", "F"])
def test_a_shared_heads_top_is_flush_with_its_sharer(slab_sites_on_the_draft,
                                                     glyph):
    """Rule 7's third clause: the head slab of a stem whose top a bowl or an
    arm leaves stands flush with that stroke's top -- the slab's wing, the
    stem and the stroke one stem past it read one height.  The serif class
    draws the step 0.000 cap stems (median, 34 faces; slab faces 0.000 -
    0.016); before the clause the slab sat on the cap line under a bowl
    carrying its overshoot, a 10-unit step on B, D, P and R."""
    _, _, profile = slab_sites_on_the_draft
    g = profile.g(glyph)
    stem = g.h_runs((0.25 if glyph in "EF" else 0.35) * profile.cap)[0]

    def top(x):
        return max(run[1] for run in g.v_runs(x))
    wing = top(stem[0] - 0.4 * profile.cap_stem)
    tops = (top(0.5 * (stem[0] + stem[1])), top(stem[1] + profile.cap_stem))
    assert all(abs(t - wing) <= 1.0 for t in tops), (glyph, wing, tops)


@pytest.mark.parametrize("glyph", ["B", "D", "E", "L"])
def test_a_shared_foots_bottom_is_flush_on_the_baseline(slab_sites_on_the_draft,
                                                        glyph):
    """Rule 7's third clause at the other end: the foot slab of a stem whose
    bottom a bowl or an arm leaves stands flush with that stroke's bottom, on
    the baseline -- the slab's wing, the stem and the stroke one stem past it
    read one height, 0.  The serif class draws the step 0.000 cap stems
    (median, 34 faces for B and D; every slab face); before the clause B's
    and D's bowls carried their overshoot 9 units under the baseline into the
    heel while the foot slab lay on it."""
    _, _, profile = slab_sites_on_the_draft
    g = profile.g(glyph)
    stem = g.h_runs(0.30 * profile.cap)[0]

    def bottom(x):
        return min(run[0] for run in g.v_runs(x))
    wing = bottom(stem[0] - 0.4 * profile.cap_stem)
    bottoms = (bottom(0.5 * (stem[0] + stem[1])),
               bottom(stem[1] + profile.cap_stem))
    assert abs(wing) <= 1.0, (glyph, wing)
    assert all(abs(b - wing) <= 1.0 for b in bottoms), (glyph, wing, bottoms)


def test_the_jaw_bar_end_is_plain(corpus):
    """The jaw's inward bar leaves a bowl, and its free end takes no slab:
    31 of 34 serif faces draw no bar there, and the 3 that do leave it
    plain.  Read on the `plain` G the serif drafts no longer draw (they take
    `barless` by their class's census), so the rule is still pinned."""
    import dataclasses as dc
    genome = api.load_genome(genome_path("serif-slab"))
    resolved = api.resolve(corpus, dc.replace(genome, alternates=()), seed=7)
    glyph = inject_renderer_params(resolved.glyphs["G"], genome, "serif")
    assert serif_module.serif_contours(glyph) == ()


def test_serif_dial_moves_the_device_and_nothing_else(corpus):
    """The bracket dial is a dial: turning it changes the ink and nothing more."""
    genome = api.load_genome(genome_path("serif-slab"))
    resolved = api.resolve(corpus, genome, seed=7)
    glyph = inject_renderer_params(resolved.glyphs["l"], genome, "serif")
    slab = serif_module.serif_contours(glyph)
    params = dict(glyph.style.renderer_params)
    params["foot_bracket"] = 0.9
    import dataclasses as dc
    bracketed = serif_module.serif_contours(
        dc.replace(glyph, style=dc.replace(glyph.style,
                                           renderer_params=params)))
    assert len(slab) == len(bracketed) == 2
    assert slab != bracketed


# ---------------------------------------------------------------------------
# 3 -- zero impact on the shipped five
# ---------------------------------------------------------------------------

def test_serif_is_registered_and_the_shipped_names_are_untouched():
    # the standard tier is what is scored against the population; showcase
    # renderers are listed by ``api.renderers.showcase()`` and pinned there
    standard = tuple(name for name in api.renderers()
                     if api.renderers.describe(name).tier == "standard")
    assert standard == ("grotesque", "monoline", "serif")


#: The shipped builds' charstring digests under ``grotesque`` at ``seed=7,
#: epoch=0``: sha256 over every compiled charstring program, in glyph order --
#: the geometry with the compiler's timestamps and name table taken out.  They
#: are read from ``tests/fixtures/build-digests.json`` (each build's ``whole``),
#: the one record of them, which ``tools/rerecord.py`` rewrites after an
#: intended outline change (naming the charstrings that moved) and stage (f)
#: of ``tools/regenerate_all.py`` checks.
#:
#: What this test adds over stage (f): it runs in the fast suite, in a process
#: the serif renderer is loaded into, so a serif change that reached into the
#: shared stroke machinery fails the suite.  Two standing properties of the
#: digest, because they say what CANNOT move one: emission order is a
#: non-event (segments are emitted in declaration order and every boolean
#: operation's input goes over in ``render.geom.canonical_order``, all of it
#: geometry), and an advance is not an outline (a charstring's leading operand
#: is the advance, so a pure spacing change moves ``.notdef`` and ``space`` and
#: no other charstring; the fixture's ``hmtx``/``kern``/``otf`` digests see it).
BUILD_DIGESTS = ROOT / "tests" / "fixtures" / "build-digests.json"


def _shipped_charstrings() -> dict[str, str]:
    import json

    builds = json.loads(BUILD_DIGESTS.read_text(encoding="utf-8"))["builds"]
    return {name: builds[f"{name}/grotesque"]["whole"]
            for name in api.shipped_genomes()}


@pytest.mark.parametrize("name", sorted(api.shipped_genomes()))
def test_serif_module_does_not_move_a_shipped_charstring(corpus, name):
    """Per-charstring proof that the reuse changed no shipped outline.

    The serif renderer reuses ``grotesque._build_strokes`` and
    ``grotesque.render``, and reuse is only safe if it is read-only.  The
    package imports every shipped renderer unconditionally, so the serif module
    is loaded here; if it had mutated anything in the shared machinery — a
    module constant, a ``_Stroke`` field, the weight law — the digest below
    would move.  It is the contract ("zero impact on the shipped five") as an
    assertion rather than as a claim in a document.
    """
    import hashlib

    genome = api.load_genome(name)
    result = api.build(corpus, genome, renderer="grotesque", seed=7, epoch=0)
    charstrings = result.font["CFF "].cff[0].CharStrings
    digest = hashlib.sha256()
    for glyph_name in sorted(charstrings.keys()):
        charstrings[glyph_name].decompile()
        digest.update(glyph_name.encode())
        digest.update(repr(charstrings[glyph_name].program).encode())
    assert digest.hexdigest() == _shipped_charstrings()[name], name


#: The cross-check on the authored stop set: it has to be exactly the set the
#: D5 heuristic recovers -- 18 sites, the same 18.  The heuristic is reproduced
#: here rather than left in the renderer, because the renderer reads the
#: authored flag and a cross-check has to compute the other answer
#: independently to be one.
def _recovered_stops(glyph):
    """The D5 rule: a stop recovered from the geometry, not read off the corpus."""
    import math

    from phene_type.render import grotesque

    strokes = grotesque._build_strokes(glyph)
    stem = float(glyph.style.stem_width)
    by_id = {segment.id: segment for segment in glyph.segments}
    out = set()
    for junction in glyph.junctions:
        if junction.kind != "joint" or len(junction.members) != 2:
            continue
        if serif_module._nearest_line(glyph.frame, junction.position[1],
                                      stem) is None:
            continue
        counts: dict[str, int] = {}
        for member in junction.members:
            segment = by_id.get(member.segment)
            if segment is not None:
                counts[segment.parent_edge] = counts.get(
                    segment.parent_edge, 0) + 1
        for member in junction.members:
            segment = by_id.get(member.segment)
            if segment is None or segment.role != "stem":
                continue
            if counts.get(segment.parent_edge, 0) >= 2 \
                    or segment.taper is not None:
                continue
            if abs(math.sin(math.radians(member.tangent_deg))) \
                    < serif_module._MIN_PLANE_SINE:
                continue
            out.add((junction.id, segment.parent_edge))
    return out


#: The eighteen, by (glyph, node, the edge whose stroke stops).  Seventeen
#: until the double-storey a's spur left the stem's foot as a corner: the foot
#: became a joint on the baseline where the stem ends, which the rule reads
#: and the corpus now authors.
#: The square bracket's corners as the D5 rule reads them on the two serif
#: DRAFTS only (their ascender and descender sit within a stem of the
#: bracket's top and foot); authored nowhere and recovered on no shipped
#: genome.  See test_the_authored_stop_set_is_exactly_the_recovered_one.
DRAFT_RECOVERED_UNAUTHORED = {
    ("bracketleft", "top", "stem"), ("bracketleft", "heel", "stem"),
    ("bracketright", "top", "stem"), ("bracketright", "heel", "stem"),
    # Phase 8 batch 6, the at sign's inner a re-placed (2026-09-22): its stem's
    # foot -- a degree-2 joint where the stem runs ON as the sweep -- sits at
    # 0.13 of cap, which on the two serif drafts is within a stem of the
    # baseline, so the geometric rule reads a stop there and on no shipped
    # genome.  The corpus authors none: the stroke does not stop, it turns,
    # and the population's serif faces slab nothing at an inner a's foot.
}
D5_SITES = {
    ("B", "heel", "stem"), ("B", "top", "stem"),
    ("D", "heel", "stem"), ("D", "top", "stem"),
    ("E", "heel", "stem"), ("E", "top", "stem"),
    ("F", "top", "stem"), ("L", "heel", "stem"),
    ("M", "l.top", "left"), ("M", "r.top", "right"),
    ("N", "l.top", "left"), ("N", "r.foot", "right"),
    ("P", "top", "stem"), ("R", "top", "stem"),
    ("a", "stem.foot", "stem"),
    ("five", "corner", "drop"), ("four", "stem.top", "stem"),
    ("one", "top", "stem"),
}


@pytest.mark.parametrize("name", SERIF_GENOMES)
def test_the_authored_stop_set_is_exactly_the_recovered_one(corpus, name):
    """The cross-check: 18 = 18, the same sites, on every genome.

    D5's verdict on the heuristic was *"the rule works; the language still has
    no name for the fact."*  The language has one, and this is the assertion
    that the name was given to the same eighteen ends the rule finds -- run,
    not quoted.  The heuristic is kept for exactly this.
    """
    _genome, resolved = _resolved(corpus, name)
    recovered = {(glyph_name,) + site
                 for glyph_name, glyph in sorted(resolved.glyphs.items())
                 for site in sorted(_recovered_stops(glyph))}
    authored = {(glyph_name,) + site
                for glyph_name, glyph in sorted(resolved.glyphs.items())
                for site in sorted(
                    (junction.id,
                     {s.id: s for s in glyph.segments}[member.segment].parent_edge)
                    for junction in glyph.junctions
                    for member in junction.members
                    if member.stop
                    and {s.id: s for s in glyph.segments}[
                        member.segment].role == "stem")}
    # The serif drafts put their ascender and descender within a stem of the
    # square bracket's measured top and foot, so the geometric rule reads a
    # stop at the bracket's corners there and nowhere else: the shipped
    # genomes set ascender = cap and recover none.  The corpus authors none
    # (the population's serif faces draw the bracket plain), so the four are
    # recorded here as the rule's own answer on those two genomes, not as
    # sites the language names.
    assert recovered - DRAFT_RECOVERED_UNAUTHORED == D5_SITES
    assert authored == D5_SITES
    assert len(authored) == 18


def test_the_authored_stop_set_is_the_same_on_every_shipped_genome(corpus):
    """A stop is a fact about the graph, so no genome may change it.

    A genome chooses WHICH graph a letter draws (an alternate), so the claim
    is per drawing: every genome that draws a glyph by the same alternate
    finds the same stops on it.  The double-storey a stops its stem at the
    foot; the single-storey a, b's device mirrored, stops nothing.  A drawing
    that stops anything stops exactly its glyph's D5 sites, so the eighteen
    are counted by glyph and site: a second drawing of one letter (the round
    bowl beside the plain one) stops the same ends and adds none.
    """
    from phene_type.schema.validate import effective_alternates

    by_drawing: dict[tuple[str, str], set] = {}
    for name in sorted(api.shipped_genomes()):
        genome = api.load_genome(name)
        resolved = api.resolve(corpus, genome, seed=7)
        chosen = effective_alternates(corpus, genome)
        for glyph_name, glyph in sorted(resolved.glyphs.items()):
            sites = frozenset(junction.id for junction in glyph.junctions
                              for member in junction.members if member.stop)
            by_drawing.setdefault((glyph_name, chosen[glyph_name]),
                                  set()).add(sites)
    assert all(len(seen) == 1 for seen in by_drawing.values()), {
        key: seen for key, seen in by_drawing.items() if len(seen) > 1}
    stops = {(glyph_name, alternate, site)
             for (glyph_name, alternate), seen in by_drawing.items()
             for site in next(iter(seen))}
    d5 = {(glyph_name, node) for glyph_name, node, _edge in D5_SITES}
    for (glyph_name, alternate), seen in by_drawing.items():
        sites = {(glyph_name, site) for site in next(iter(seen))}
        assert not sites or sites == {s for s in d5 if s[0] == glyph_name}, \
            (glyph_name, alternate, sorted(sites))
    assert {(glyph_name, site) for glyph_name, _alt, site in stops} == d5
    assert len(d5) == 18
    assert ("a", "double_storey", "stem.foot") in stops


@pytest.mark.parametrize("name", SERIF_GENOMES)
def test_serif_genome_builds_the_whole_corpus(corpus, name):
    """The §6 checklist's first item, for this renderer and these genomes."""
    genome = api.load_genome(genome_path(name))
    result = api.build(corpus, genome, renderer="serif", seed=7, epoch=0)
    assert len(result.compiled) == len(corpus.characters)


@pytest.mark.parametrize("name", sorted(api.shipped_genomes()))
def test_serif_renderer_survives_every_shipped_genome(corpus, name):
    """RENDERERS.md §6's first checklist item, for the serif renderer."""
    genome = api.load_genome(name)
    result = api.build(corpus, genome, renderer="serif", seed=7, epoch=0)
    assert len(result.compiled) == len(corpus.characters)


def test_serif_build_is_byte_identical_twice(corpus):
    """Determinism, the §6 checklist's second item."""
    genome = api.load_genome(genome_path("serif-slab"))
    first = api.build(corpus, genome, renderer="serif", seed=7, epoch=0)
    second = api.build(corpus, genome, renderer="serif", seed=7, epoch=0)
    for name in sorted(first.outlines):
        assert first.outlines[name] == second.outlines[name], name


@pytest.mark.parametrize("genome_name", SERIF_GENOMES)
def test_the_drawn_glyph_holds_every_slab_and_the_whole_body(corpus,
                                                              genome_name):
    """No ink the body or a slab holds is missing from the drawn outline.

    skia's multi-operand union can drop a piece without changing the bounds
    or the largest operand's area, which is all ``hygiene.union`` checks;
    once a width moved by a third of a unit, the slab V lost a wedge of its
    right stroke under its head slab and drew it white.  The serif renderer
    unions through ``hygiene.union_with_pieces``, which reads the body's net
    area and each slab's ink outside the answer."""
    from phene_type import hygiene
    from phene_type.render import grotesque

    genome, resolved = _resolved(corpus, genome_name)
    lost = []
    for name, glyph in sorted(resolved.glyphs.items()):
        glyph = inject_renderer_params(glyph, genome, "serif")
        slabs = serif_module.serif_contours(glyph)
        if not slabs:
            continue
        body = grotesque.render(glyph).contours
        # rule 7's third clause cuts the body's ink past a shared head's or
        # foot's line on purpose; the body the drawing must hold is the rest
        cuts = serif_module._shared_head_cuts(
            glyph, grotesque._build_strokes(glyph))
        if cuts:
            body = hygiene.normalize_directions(hygiene.difference(body, cuts))
        drawn = serif_module.render(glyph).contours
        if not hygiene._holds(drawn, body, slabs):
            lost.append(name)
    assert lost == []
