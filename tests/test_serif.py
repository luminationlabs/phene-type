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

ROOT = Path(__file__).resolve().parents[1]
SERIF_GENOMES = ("serif-slab", "serif-transitional")


@pytest.fixture(scope="module")
def corpus():
    return api.load_corpus()


def _resolved(corpus, genome_name):
    genome = api.load_genome(str(ROOT / "genomes" / "draft" / f"{genome_name}.yaml"))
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

#: glyph -> how many serifs the rule draws on it, at the shipped dials: 116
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
    "zero": 0, "one": 1, "two": 1, "three": 0, "four": 1, "five": 2,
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
    # 116 -> 122 with Phase 8 batch 3: the arms of `<`, `>` and `^` are
    # `role: arm`, which is a serif role, so this renderer slabs their free
    # ends -- two apiece and six in all.  `+`, `=` and `~` grow none (a
    # crossbar's ends and a spine's are not serif roles).  Whether a serif
    # face SHOULD slab an angle bracket was then an open renderer question,
    # with `|`, `[` and `/`; the census below settled it for all but `|`.
    # 122 -> 126 with Phase 8 batch 4: the square bracket's two arms are
    # `role: arm` too and end free at the body edge, so each bracket takes
    # two more; the brace's spine ends take none.
    # 126 -> 127 with batch 5: the percent sign's diagonal is a `leg` and
    # takes a slab at its upper end; the number sign's uprights are legs
    # too but end off any metric line, and its bars are crossbars.
    # 127 -> 121 once a diagonal arm's vertical-cut slab was held to the
    # metric lines: the angle brackets' four ends and the caret's two feet
    # lose theirs (the population draws all six plain); K's arm at the cap
    # corner keeps its own.
    # 121 -> 122 with the asterisk: its top spoke ends with a horizontal cut
    # at 1.054 of cap, which on THIS draft lands on the ascender line, so the
    # horizontal-cut door reads a stroke ending on a metric line and slabs
    # it; the shipped sans genomes set ascender = cap and slab none.
    # 122 -> 120 once the arriving-rail cut reached the heads: the stem tops
    # of `q` and the single-storey `g` carried their one-sided wedge LEFT,
    # over the bowl that arrives there, and with that wing cut nothing of
    # the slab is left to draw.
    # 120 -> 113 with the slab-site census (tools/measure_slab_sites.py):
    # a diagonal end on a line takes a slab only where its stroke meets a
    # standing stroke, so the seven's foot and the percent sign's diagonal
    # top lose theirs; a horizontal arm's free end only where the arm leaves
    # a straight stroke inside the frame, so G's jaw bar (off its bowl) and
    # the square brackets' four arms (off a stem spanning the frame) lose
    # theirs.
    # 113 -> 114 with G's `barless` form, which the serif drafts take by
    # their class's census: its jaw takes a slab across its top (rule 6).
    # 114 -> 112 with the shared head's far wing (rule 7): the one's and the
    # four's stem heads, shared from the left, take none.
    assert sum(counts.values()) == 112          # 117 before the rail cut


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
    # once a head shared from the left takes none (the one, the four)
    assert junctions == 15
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
    assert total == 113 > junctions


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

    genome = api.load_genome(str(ROOT / "genomes" / "draft" / "serif-slab.yaml"))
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

    genome = api.load_genome(str(ROOT / "genomes" / "draft" / "serif-slab.yaml"))
    result = api.build(corpus, genome, renderer="serif", seed=7, epoch=0)
    path = tmp_path_factory.mktemp("slab-sites") / "serif-slab.otf"
    api.save_font(result.font, path)
    profile = mw.WideProfile(str(path), "ours", "serif", None)
    return probe_mod, probe_mod.measure_face(profile)


@pytest.mark.parametrize("measure", [
    "n_left_foot_flare_over_lc_stem", "H_left_foot_flare_over_cap_stem",
    "A_left_foot_flare_over_cap_stem", "E_top_arm_end_flare_over_cap_stem",
    "N_left_head_far_wing_over_cap_stem"])
def test_the_slab_sites_the_class_slabs_are_slabbed(slab_sites_on_the_draft,
                                                    measure):
    """The census's controls: where 34 of 34 serif faces slab, so do we."""
    probe_mod, reading = slab_sites_on_the_draft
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
    probe_mod, reading = slab_sites_on_the_draft
    assert reading[measure] < probe_mod.NONE, (measure, reading.get(measure))


def test_the_jaw_bar_end_is_plain(corpus):
    """The jaw's inward bar leaves a bowl, and its free end takes no slab:
    31 of 34 serif faces draw no bar there, and the 3 that do leave it
    plain.  Read on the `plain` G the serif drafts no longer draw (they take
    `barless` by their class's census), so the rule is still pinned."""
    import dataclasses as dc
    genome = api.load_genome(str(ROOT / "genomes" / "draft" / "serif-slab.yaml"))
    resolved = api.resolve(corpus, dc.replace(genome, alternates=()), seed=7)
    glyph = inject_renderer_params(resolved.glyphs["G"], genome, "serif")
    assert serif_module.serif_contours(glyph) == ()


def test_serif_dial_moves_the_device_and_nothing_else(corpus):
    """The bracket dial is a dial: turning it changes the ink and nothing more."""
    genome = api.load_genome(str(ROOT / "genomes" / "draft" / "serif-slab.yaml"))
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


#: sha256 over every shipped genome's compiled charstring programs, in glyph
#: order, built through ``grotesque`` at ``seed=7, epoch=0``.  A digest and not
#: the OTF's own hash, because a charstring program is the geometry with the
#: compiler's timestamps and its name table taken out.  `tools/f7_report.py`
#: is the loop that computes it.
#:
#: What it guards: **the serif module changes no shipped outline.**  The
#: digests are read off a tree the serif renderer is loaded into, so a serif
#: change that reached into the shared stroke machinery would move one.  They
#: are re-recorded whenever a resolver rule, a genome value or a ledger row
#: moves ink ON PURPOSE, and every such re-recording is accompanied by a
#: per-charstring diff that names the glyphs that moved and the row or rule
#: that moved each -- that diff, not the digest, is what shows the movement
#: was intended.
#:
#: FOUR entries, not five: `reference-fit` is RETIRED.
#: Generated as its own style class it was byte-identical to
#: `neutral-grotesque`, and on §f4, the single-face exam it existed for, the
#: generated genome scored median raw soft IoU 0.819 against the hand fit's
#: 0.740, so the fit genome no longer earned its place.
#: The test parametrises over `api.shipped_genomes()`, so it follows the
#: retirement without a list to keep in step.
#:
#: Two standing properties these digests have been used to establish, both
#: worth keeping because they say what CANNOT move a digest:
#:
#: * **Emission order is a non-event.**  `ResolvedGlyph.segments` is emitted in
#:   the corpus file's DECLARATION order (`Segment.order`), no renderer sorts a
#:   segment by name, and every set of contours handed to a boolean operation
#:   goes over in `render.geom.canonical_order` -- bounding box, cubic count,
#:   signed area, rotation-canonical point cycle, all of it geometry.  With
#:   that in place, reversing the emission order of every glyph's edge blocks
#:   and rebuilding all twelve builds moves **0 charstrings**.  A rename, and
#:   any reordering of a description, is an F7 non-event by construction and
#:   not by luck.
#: * **An advance is not an outline.**  A CFF charstring's leading operand is
#:   the glyph's ADVANCE (width minus `nominalWidthX`), so a glyph whose
#:   advance changes has a different program with identical drawing operators.
#:   That is why `.notdef` and `space` are the two charstrings a pure spacing
#:   change moves, and the only two.  `tools/f7_report.py` also records an
#:   `hmtx` / `kern` / `otf` digest per build so a spacing change is visible to
#:   the signature even where no charstring moves at all.
#:
#: One shared-letter fact the diffs keep turning up: `corpus/uppercase/S.yaml`
#: is `from: s/plain`, so one control moves `s` and `S` both.
#: Re-recorded when §13.1's envelope check stopped reading a
#: `derive: -row(<its own key>)` neutral's band unnegated, so g's
#: `tail_depth` and j's `tail_descent` -- two dials two genome sources held as
#: written-out overrides naming that very defect -- became derived.  Twenty
#: charstrings over the twelve builds, **g and j and nothing else**.
#: Re-recorded when `near:` left the grammar and `meets: around:` took over
#: stating where round a ring host a member leaves it.  The junction-angle
#: probe's own control REFUSED every closure, so the six sites are seeds
#: still, each pinned to the angle the retired hint produced on the REFERENCE
#: genome -- which is why `neutral-grotesque` and `test-single-storey` are
#: byte-identical below and only the genomes whose old crossing differed
#: from the reference's move.  Sixteen charstrings over the twelve builds, ten
#: over the eight this dict gates: `humanist` **Q g nine six**,
#: `test-double-storey` **g**, and nothing else.
#: Re-recorded when `demo-contrast` joined the shipped set.  It is the shared-knob worked example -- `neutral-grotesque`
#: with one line, `axes: {contrast: 0.8}` -- so it is a NEW build and moves no
#: existing charstring; the other four digests below are unchanged.
#: Re-recorded when `roles.spine.slope` became a population read.  The
#: envelope's `as: row(s_spine_angle_deg) - 180` made the row readable, the
#: authored -18 (and humanist's -27) went, and every genome took its class's
#: own mean -- so **S** and **s** move in all five builds and nothing else does.
#: Re-recorded when Phase 8's batches 1 and 2 landed six characters
#: (`quotedbl` `grave` `underscore` `bar` `slash` `backslash`).  The digest
#: runs over EVERY charstring in the build, so six new glyphs move it in all
#: five; `tests/fixtures/build-digests.json`, which digests each build's
#: parts separately, is where the claim that no EXISTING charstring moved is
#: checked, and `tools/f7_report.py --drafts` re-reads it (`whole` and `otf`
#: moved in all fourteen builds, `hmtx` with them; no other glyph's outline
#: did).
#: Re-recorded when Phase 8's batch 3 landed six more (`plus` `equal` `less`
#: `greater` `asciicircum` `asciitilde`), for the same reason and with the
#: same evidence: the six new charstrings move the whole-build digest in all
#: five, and a per-glyph comparison of every charstring against the previous
#: build (same renderer, seed 7, epoch 0) reports SIX ADDED AND NONE MOVED.
#: Re-recorded when Phase 8's batch 6 landed the at sign (`at`), the corpus's
#: hundredth character, for the same reason and with the same evidence: the one
#: new charstring moves the whole-build digest in all five, and
#: `tools/f7_report.py` over the fourteen builds reports **at and nothing
#: else** against the previous commit -- ONE ADDED AND NONE MOVED.
#: Re-recorded AGAIN for that same landing, when `tools/measure_wide.py`'s
#: overlap-removal list grew to cover the symbols: a probe that reasons about
#: contours now sees the glyph as it RENDERS rather than as it was
#: constructed, so the at sign's twenty population rows were all re-read on
#: the rendered shape -- 72 faces where they had read 71, and 69 rather than
#: 65 on the two tail rows.  That moved the eight `at@` dials in all seven
#: genomes and so the at's outline in all fourteen builds; `tools/f7_report.py
#: --diff` reports **at and nothing else** per build, and these five digests
#: move with it.  They move a THIRD time for that same character, and for the
#: defect the first two landings shipped: the ring was wound CLOCKWISE, the
#: specimen sheet showed it and no gate did.  The sweep now runs counter-clockwise, and
#: its free end is placed from `tools/skeleton.py`, a new instrument that
#: thins the glyph to a one-pixel ridge and reads its free ends and meetings
#: by crossing number -- where the ink recipe it replaces read the ring's own
#: wall as the tail and so drew the tail ON the ring, sealing a counter the
#: population leaves open.  Two of the at's population rows are withdrawn and
#: four land in their place; `tools/f7_report.py --diff` again reports **at
#: and nothing else** per build.  They move once more when the grotesque
#: renderer's rail fit is made knot-aligned (`grotesque._rail`): every glyph
#: whose edge is split at a through-node moves a few units where a fit used
#: to straddle a knot, 30-35 per grotesque build, and no monoline build
#: moves at all.  And once more when a member's seat on its host lands
#: (`grotesque._seat_on_host`, `_relief_sides`, `_RAIL_MIN_SPAN`): the
#: glyphs whose stroke arrives along a host -- the 6/9 arcs, the arches of
#: h m n u, the bowls of a b d g p q, the r, the at, the comma's and
#: semicolon's tails -- 12 to 16 per grotesque build, again no monoline.
#: And the six alone when the seat stops folding a rail back on itself
#: (its end already past the host's section is cut there instead).  And
#: every bowl -- 41 to 42 glyphs per build, monoline included -- when the
#: measured bowl exponent is applied (squareness 0.10 -> 0.078, the
#: humanist's 0.02 -> 0.071) with the six's and nine's arc leaving their
#: loop along its tangent.  And the at alone, a fourth time for that
#: character, when its tail's end becomes a derived mouth and its sweep
#: leaves the bowl's foot through the population's turn (2026-09-25).  And
#: the five arched glyphs -- U h m n u -- when `$shoulder.entry_angle` is
#: solved against the population's arch centreline (2026-09-27): 18 -> 51
#: on the grotesque, 32 -> 25 on the humanist.  And the eight glyphs that
#: carry a shoulder edge -- U a f h m n r u -- when the arch's weight became
#: the population's ramp (`$shoulder.rise_weight` / `fall_weight`, the
#: crown's `taper` derived from its own row, 2026-09-27).  And the
#: double-storey a alone when a free shoulder end on the crown's half of the
#: glyph became a hook that keeps the crown's weight (2026-11-23).  And the
#: humanist's a e six nine at when its unmeasured `$aperture.openness` 1.25
#: went back to the identity (2026-11-23).  And demo-contrast's 76 contrast-
#: bearing glyphs when the `contrast` axis began gearing `weights.contrast`
#: (2026-11-23).  And the double-storey a alone when its hook's end was placed
#: by its tip's ink, `ink(dof(hook_tip_inset))` (2026-11-23).  And five six
#: nine on every build when the three free ends took the rows that read
#: where each stroke ends and an end on its own extreme waypoint's line
#: became that extreme (2026-11-23).  And S s dollar asciitilde on every
#: build when `$spine.slope` moved to the spine centreline's own row,
#: `s_spine_centreline_angle_deg` (the dollar welds the s's spine, the tilde
#: takes the slope; 2026-11-23).  And the humanist's A C G H R S T U V X Y Z
#: when a width name came to hold only the members its class draws alike,
#: so the humanist S and C took their own rows (2026-11-23).
#: And the s on every build when `spine.tension` was bound to the s's
#: bowls' measured exponent through `kappa` (2026-11-24).
#: And the S and the dollar on every build when a borrowed stroke came to read
#: its shape-stage style where it was declared, so they take the s's
#: tension (2026-11-24).
#: And the 2 on every build when its shoulder took the population's place
#: for the turn into the diagonal and its head that diagonal's weight
#: (2026-11-24).
#: And the six and the nine on the four grotesque-class builds when an arc
#: leaving a ring tangentially came to be cut short of the ring (2026-11-24).
#: And the B on every build when its bowls came to share one waist bar
#: (2026-11-24).
#: And the six on every build when its arc came to turn into its crown from
#: its side's own extreme and to leave its loop at the loop's side
#: (2026-11-24).
#: And the nine on every build when its tail came to turn under from its
#: side's own extreme at its row-read bottom column (2026-11-24).
#: And the double-storey g on humanist and test-double-storey when its loop
#: came to start where its class starts it (2026-11-26).
#: And every charstring on every build, ink unchanged, when every contour came
#: to start at its lowest, then leftmost, point so that macOS and Linux
#: builds agree byte for byte (2026-11-27).
#: And the a on every double-storey build when its spur came to leave the
#: stem's foot as a corner, standing on the baseline at every weight
#: (2026-11-29).
#: And the j on every build when its tail's end came to stand level with the
#: tail's own bottom, on the left limit (2026-11-30).
#: And the k on every build when its arm came to end one step inboard of the
#: right limit, as the K's does, its angle what the joint and the width make
#: it (2026-11-30).
#: And the f and the r on every build when their widths came to be read
#: from their own ink-width rows (2026-11-30).
#: And the f on every build when its hook's end came to stand level with
#: the hook's crown (2026-11-30).
#: And the s, the S and the dollar sign on every build when the s's upper
#: side came to stand on its ink row, holding the letter upright at every
#: weight and width (2026-12-02).
#: And the five on every build when its bowl's right extreme came to
#: stand at the population's skeleton reading of that extreme (2026-12-02).
#: And the three on every build when its two free ends came to stand where
#: the population ends them (2026-12-02).
#: And the single-storey g on every build that draws it when its tail came
#: to turn off its stem where its class turns it (2026-12-02).
#: And the s, the S and the dollar sign on the four grotesque-class builds
#: when the upper terminal came to stand its class's reach inside the right
#: limit (2026-12-03).
#: And n, m, h and u on every build when an arch whose far end is not a
#: springing came to crown at its class's measured column, its springing
#: quadrant on its stated superellipse and the crown G2 (2026-12-03).
#: And every glyph with a tail -- comma, g, j, t, y, J, Q, the question mark,
#: the quotes and the semicolon, and the humanist's tailed l -- when a tail
#: came to run horizontal at the round's weight (2026-12-03).
#: And a, c, r, 2, 3 and 5 on every build that draws them when a cut end came
#: to be as wide as the swell its description declares (2026-12-03).
#: And the 4, t, f and plus on every build when two straight strokes crossing
#: square came to keep their plain width through the node (2026-12-04).
SHIPPED_CHARSTRINGS = {
    "demo-contrast":
        "553b46ca3f2dcf5a8661ea1f913af43823c26095a5a82c517bbe8911af7b8a3d",
    "humanist":
        "527d9a61c126d231af967e984e31fbae7b4379e8dc3083c39b814e4afcc4c1d2",
    "neutral-grotesque":
        "cd898a543c2446c7426300b76e0c22278e96db190511973c6e6b67fa8f22b971",
    "test-double-storey":
        "ea1a729c768b8f6250004089f1362b95814ccb799fb8ead2bdc5851eecd3de78",
    "test-single-storey":
        "5255ad29bb62008ddfcca51ec3f43dc44623bcd520ded1420e94ca0cb9d2e0e0",
}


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
    assert digest.hexdigest() == SHIPPED_CHARSTRINGS[name], name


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
    foot; the single-storey a, b's device mirrored, stops nothing.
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
    assert len(stops) == 18
    assert ("a", "double_storey", "stem.foot") in stops


@pytest.mark.parametrize("name", SERIF_GENOMES)
def test_serif_genome_builds_the_whole_corpus(corpus, name):
    """The §6 checklist's first item, for this renderer and these genomes."""
    genome = api.load_genome(str(ROOT / "genomes" / "draft" / f"{name}.yaml"))
    result = api.build(corpus, genome, renderer="serif", seed=7, epoch=0)
    assert len(result.compiled) == 101


@pytest.mark.parametrize("name", sorted(api.shipped_genomes()))
def test_serif_renderer_survives_every_shipped_genome(corpus, name):
    """RENDERERS.md §6's first checklist item, for the serif renderer."""
    genome = api.load_genome(name)
    result = api.build(corpus, genome, renderer="serif", seed=7, epoch=0)
    assert len(result.compiled) == 101


def test_serif_build_is_byte_identical_twice(corpus):
    """Determinism, the §6 checklist's second item."""
    genome = api.load_genome(str(ROOT / "genomes" / "draft" / "serif-slab.yaml"))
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
        drawn = serif_module.render(glyph).contours
        if not hygiene._holds(drawn, body, slabs):
            lost.append(name)
    assert lost == []
