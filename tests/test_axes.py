"""Shared knobs: the axis registry, the genome's `axes:` block, `widths.scale`.

The project's headline objective in one file — *a few high-level axes drive
many correlated style parameters, while every individual parameter stays
tweakable*.  What is asserted here is the resolution rule and nothing about
taste: an axis at each pole puts every parameter it drives at that pole, an
`off-axis()` pin beats the axis, a plain value beside an active axis is
refused by name, a coordinate outside the observed envelope has to say so, and
a genome with no `axes:` block is the genome it was before axes existed.
"""

from __future__ import annotations

import textwrap

import pytest

from phene_type import api
from phene_type.model.errors import SchemaError
from phene_type.resolver import resolve
from phene_type.schema import axes as axes_module
from phene_type.schema.loader import base_params, load_genome

SHIPPED_WITHOUT_AXES = ("humanist", "neutral-grotesque",
                        "test-double-storey", "test-single-storey")


@pytest.fixture(scope="module")
def corpus():
    return api.load_corpus()


def _dial(genome, drive):
    """The value *drive* writes, wherever in the genome it writes it."""
    if drive.role == "weights":
        return genome.weights[drive.param]
    return genome.roles[drive.role][drive.param]


# ---------------------------------------------------------------------------
# the registry
# ---------------------------------------------------------------------------

def test_the_registry_loads_and_every_driven_carrier_is_a_genome_dial():
    """A gearing that writes nowhere is worse than no gearing at all."""
    registry = api.load_axes()
    assert registry.names() == ("contrast", "spine-asymmetry", "weight")
    known = base_params()
    for name in registry.names():
        axis = registry[name]
        for carrier, drive in axis.drives.items():
            if drive.role == "weights":
                assert drive.param in axes_module.WEIGHT_DIALS, carrier
            else:
                assert drive.role in known, carrier
                assert drive.param in known[drive.role], carrier
            assert isinstance(drive.at0, float) and isinstance(drive.at1, float)
            assert abs(drive.r) >= 0.5, carrier
            assert drive.measure


def test_every_recorded_gearing_says_why_it_is_not_applied():
    registry = api.load_axes()
    for name in registry.names():
        for carrier, drive in registry[name].not_driven.items():
            assert drive.why, f"{name}/{carrier}"


def test_contrast_drives_the_five_parameters_stated_in_their_own_units():
    """The adoption rule, read back off the file the tool wrote."""
    drives = api.load_axes()["contrast"].drives
    assert sorted(drives) == ["bowl.weight", "crossbar.height",
                              "crossbar.weight", "junction.taper",
                              "weights.contrast"]


def test_the_spine_slope_is_recorded_because_its_envelope_binds_another_row():
    """`spine.slope` reads the spine CENTRELINE's direction
    (`s_spine_centreline_angle_deg`, 2026-11-23); the study fitted the ink
    runs' middles (`s_spine_angle_deg`), seven degrees steeper on the
    population, so the adoption rule records the gearing and drives nothing."""
    recorded = api.load_axes()["contrast"].not_driven["spine.slope"]
    assert recorded.measure == "s_spine_angle_deg"
    assert "binds another row" in recorded.why
    assert "s_spine_centreline_angle_deg" in recorded.why


def test_contrast_drives_the_thin_over_thick_ratio():
    """The axis's headline dial: the round's thin stroke over its thick.

    `weights.contrast` is the row `o_contrast_h_over_v` itself -- the
    generator writes it from that row unconverted -- so the gearing drives it
    and the poles run from a near-monoline round to a modulated one.
    """
    drive = api.load_axes()["contrast"].drives["weights.contrast"]
    assert drive.path == "weights.contrast"
    assert drive.measure == "o_contrast_h_over_v"
    assert not drive.as_
    assert drive.r <= -0.5
    assert drive.at1 < drive.at0


def test_a_converted_gearing_states_its_poles_in_the_dials_own_units():
    """`junction.taper` is the relief; the row is the ink the joint keeps.

    The gearing drives THROUGH the binding's `as:`: `--adopt` pushes both
    poles through it, keeps the row's own readings beside them, and the
    registry applies nothing further -- so the whole of the conversion is
    visible in the file and none of it is hidden in the loader.
    """
    from phene_type.schema.envelopes import through_derive

    drive = api.load_axes()["contrast"].drives["junction.taper"]
    assert drive.as_ == "1 - row(font_junction_over_naive_ratio)"
    assert drive.measured_at0 == pytest.approx(0.8526)
    assert drive.measured_at1 == pytest.approx(0.721)
    assert drive.at0 == pytest.approx(0.1474)
    assert drive.at1 == pytest.approx(0.279)
    for pole, raw in ((drive.at0, drive.measured_at0),
                      (drive.at1, drive.measured_at1)):
        assert pole == pytest.approx(through_derive(drive.as_, raw), abs=1e-4)


def test_a_converted_gearing_without_its_raw_poles_is_refused(tmp_path):
    path = tmp_path / "axes.yaml"
    path.write_text(textwrap.dedent("""\
        study: {artifact: nowhere}
        axes:
          invented:
            doc: made up
            factor: f1
            stability: moderate
            var_explained: 0.1
            drives:
              spine.slope:
                at0: -25.0
                at1: -33.0
                r: -0.662
                measure: s_spine_angle_deg
                as: row(s_spine_angle_deg) - 180
        """))
    with pytest.raises(SchemaError) as caught:
        axes_module.load_axes(path)
    assert "measured_at0" in str(caught.value)


def test_a_gearing_whose_carrier_is_no_genome_dial_is_refused(tmp_path):
    path = tmp_path / "axes.yaml"
    path.write_text(textwrap.dedent("""\
        study: {artifact: nowhere}
        axes:
          invented:
            doc: made up
            factor: F9
            stability: moderate
            var_explained: 0.1
            drives:
              bowl.nonesuch: {at0: 0.0, at1: 1.0, r: 0.9, measure: m}
        """))
    with pytest.raises(SchemaError) as caught:
        axes_module.load_axes(path)
    assert "bowl.nonesuch" in str(caught.value)


def test_a_gearing_missing_r_is_refused(tmp_path):
    path = tmp_path / "axes.yaml"
    path.write_text(textwrap.dedent("""\
        axes:
          invented:
            doc: made up
            factor: F9
            stability: moderate
            var_explained: 0.1
            drives:
              bowl.weight: {at0: 1.0, at1: 1.1, measure: m}
        """))
    with pytest.raises(SchemaError) as caught:
        axes_module.load_axes(path)
    assert "r" in str(caught.value)


# ---------------------------------------------------------------------------
# the genome's axes: block
# ---------------------------------------------------------------------------

def _genome_text(axes_block: str, extra_roles: str = "",
                 weights: str | None = None) -> str:
    """A minimal genome file, with an `axes:` block spliced in.

    Under the `contrast` axis the file states no `weights.contrast`, which
    that axis drives, exactly as a generated genome does.
    """
    if weights is None:
        weights = ("{stem: 78}" if "contrast" in axes_block
                   else "{stem: 78, contrast: 0.9}")
    return textwrap.dedent(f"""\
        name: probe
        version: 0
        serif: false
        style: grotesque
        {axes_block}
        metrics: {{upm: 1000, x_height: 518, cap_height: 700, ascender: 740,
                  descender: -200, overshoot: 10}}
        weights: {weights}
        widths: {{n@width: 0.5}}
        roles:
          bowl: {{squareness: 0.1}}
        {extra_roles}
        alternates: []
        """)


def _write(tmp_path, text: str):
    path = tmp_path / "probe.yaml"
    path.write_text(text)
    return path


@pytest.mark.parametrize("t,pole", [(0, "at0"), (1, "at1")])
def test_each_pole_puts_every_driven_parameter_at_that_pole(tmp_path, t, pole):
    genome = load_genome(_write(tmp_path,
                                _genome_text(f"axes: {{contrast: {t}}}")))
    for carrier, drive in api.load_axes()["contrast"].drives.items():
        assert _dial(genome, drive) == getattr(drive, pole), carrier
        assert genome.axis_driven[drive.path] == "contrast"


def test_a_coordinate_between_the_poles_is_the_linear_gearing(tmp_path):
    genome = load_genome(_write(tmp_path,
                                _genome_text("axes: {contrast: 0.25}")))
    drive = api.load_axes()["contrast"].drives["bowl.weight"]
    assert genome.roles["bowl"]["weight"] == pytest.approx(
        drive.at0 + 0.25 * (drive.at1 - drive.at0))


def test_an_off_axis_pin_wins(tmp_path):
    genome = load_genome(_write(tmp_path, _genome_text(
        "axes: {contrast: 1.0}",
        '  crossbar: {height: "off-axis(0.55)"}')))
    assert genome.roles["crossbar"]["height"] == 0.55
    assert genome.axis_pinned == ("roles.crossbar.height",)
    assert "roles.crossbar.height" not in genome.axis_driven
    # and the parameters it did NOT pin still moved
    assert genome.roles["bowl"]["weight"] == \
        api.load_axes()["contrast"].drives["bowl.weight"].at1


def test_a_plain_pin_under_an_active_axis_is_refused_by_name(tmp_path):
    path = _write(tmp_path, _genome_text("axes: {contrast: 1.0}",
                                         "  crossbar: {height: 0.55}"))
    with pytest.raises(SchemaError) as caught:
        load_genome(path)
    message = str(caught.value)
    assert "crossbar/height" in message
    assert "off-axis(" in message


def test_a_weight_the_axis_drives_is_pinned_the_same_way(tmp_path):
    genome = load_genome(_write(tmp_path, _genome_text(
        "axes: {contrast: 1.0}",
        weights='{stem: 78, contrast: "off-axis(0.9)"}')))
    assert genome.weights["contrast"] == 0.9
    assert "weights.contrast" in genome.axis_pinned
    assert "weights.contrast" not in genome.axis_driven


def test_a_plain_weight_under_an_active_axis_is_refused_by_name(tmp_path):
    path = _write(tmp_path, _genome_text(
        "axes: {contrast: 1.0}", weights="{stem: 78, contrast: 0.9}"))
    with pytest.raises(SchemaError) as caught:
        load_genome(path)
    message = str(caught.value)
    assert "weights/contrast" in message
    assert "off-axis(" in message


def test_a_genome_with_no_contrast_and_no_axis_is_refused(tmp_path):
    with pytest.raises(SchemaError) as caught:
        load_genome(_write(tmp_path, _genome_text("", weights="{stem: 78}")))
    assert "contrast" in str(caught.value)


def test_an_off_axis_weight_no_active_axis_drives_is_refused(tmp_path):
    path = _write(tmp_path, _genome_text(
        "", weights='{stem: 78, contrast: "off-axis(0.9)"}'))
    with pytest.raises(SchemaError) as caught:
        load_genome(path)
    assert "weights/contrast" in str(caught.value)


def test_an_off_axis_pin_no_active_axis_drives_is_refused(tmp_path):
    path = _write(tmp_path, _genome_text(
        "", '  spine: {slope: "off-axis(-18)"}'))
    with pytest.raises(SchemaError) as caught:
        load_genome(path)
    assert "spine/slope" in str(caught.value)


def test_beyond_observed_parses_and_extrapolates(tmp_path):
    genome = load_genome(_write(tmp_path, _genome_text(
        'axes: {contrast: "beyond-observed(1.3)"}')))
    assert genome.axes["contrast"].t == 1.3
    assert genome.axes["contrast"].beyond_observed
    drive = api.load_axes()["contrast"].drives["bowl.weight"]
    assert genome.roles["bowl"]["weight"] == pytest.approx(
        drive.at0 + 1.3 * (drive.at1 - drive.at0))
    # ... and it is past at1, which is what "beyond observed" means
    assert genome.roles["bowl"]["weight"] > drive.at1


def test_a_bare_coordinate_outside_the_envelope_is_refused(tmp_path):
    with pytest.raises(SchemaError) as caught:
        load_genome(_write(tmp_path, _genome_text("axes: {contrast: 1.3}")))
    assert "beyond-observed" in str(caught.value)


def test_an_unknown_axis_names_the_ones_that_exist(tmp_path):
    with pytest.raises(SchemaError) as caught:
        load_genome(_write(tmp_path, _genome_text("axes: {invented: 0.5}")))
    assert "contrast" in str(caught.value)


def test_an_axis_that_drives_nothing_warns_loudly(tmp_path):
    with pytest.warns(UserWarning, match="drives no style parameter"):
        load_genome(_write(tmp_path, _genome_text("axes: {weight: 0.5}")))


# ---------------------------------------------------------------------------
# with_params
# ---------------------------------------------------------------------------

def test_with_params_on_an_axis_regears_every_dial_it_drives():
    genome = api.load_genome("demo-contrast")
    moved = genome.with_params({"axes.contrast": 0.0})
    for carrier, drive in api.load_axes()["contrast"].drives.items():
        if drive.path in genome.axis_driven:
            assert _dial(moved, drive) == drive.at0, carrier
    # the pin is the genome's own number and does not move with the axis.
    # `junction.taper` is the pinned one: `spine.slope` stopped being pinned
    # when it became a population read.
    assert "roles.junction.taper" in genome.axis_pinned
    assert moved.roles["junction"]["taper"] == genome.roles["junction"]["taper"]
    assert genome.axes["contrast"].t == 0.8, "the receiver is unchanged"


def test_setting_a_driven_dial_by_hand_takes_it_off_the_axis():
    genome = api.load_genome("demo-contrast")
    mine = genome.with_params({"roles.bowl.weight": 1.05})
    assert "roles.bowl.weight" not in mine.axis_driven
    assert "roles.bowl.weight" in mine.axis_pinned
    assert mine.with_params({"axes.contrast": 0.0}).roles["bowl"]["weight"] \
        == 1.05


def test_describe_genome_reports_a_geared_dial_by_its_axis():
    dials = {d.path: d for d in
             api.describe_genome(api.load_genome("demo-contrast"))}
    assert dials["roles.bowl.weight"].kind == "axis:contrast"
    assert dials["roles.crossbar.height"].kind == "axis:contrast"
    assert dials["roles.spine.slope"].kind == "roles"
    assert dials["weights.contrast"].kind == "axis:contrast"
    assert dials["roles.junction.taper"].kind == "roles"
    assert dials["axes.contrast"].value == 0.8


# ---------------------------------------------------------------------------
# widths.scale
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("name", SHIPPED_WITHOUT_AXES)
def test_a_shipped_genome_states_no_axis_and_scales_by_one(name):
    genome = api.load_genome(name)
    assert genome.axes == {}
    assert genome.axis_driven == {}
    assert genome.width_scale == 1.0


def _drawn(corpus, genome):
    from phene_type.resolver.resolve import drawn_widths
    return drawn_widths(corpus, genome)


def test_width_scale_keeps_the_strokes_and_scales_the_white(corpus):
    """The rule: a width whose glyphs a horizontal cut crosses k times is
    drawn ``k * stem + scale * (width - k * stem)`` wide.  The genome's table
    stays the one it states; the resolver draws the scale."""
    genome = api.load_genome("neutral-grotesque")
    stem = genome.weights["stem"] / genome.metrics["upm"]
    for scale in (0.7, 1.1, 1.3):
        scaled = genome.with_params({"widths.scale": scale})
        assert scaled.width_scale == scale
        assert scaled.widths == genome.widths
        drawn = _drawn(corpus, scaled)
        assert set(drawn) == set(genome.widths)
        # n and o: two strokes; m: three
        for key, k in (("n@width", 2), ("o@width", 2), ("m@width", 3)):
            w = genome.widths[key]
            assert drawn[key] == pytest.approx(k * stem + scale * (w - k * stem)), key
        # a width stated in stems is a weight, not a width
        for key in genome.stem_widths:
            assert drawn[key] == genome.widths[key], key


def test_width_scale_of_one_is_the_exact_identity(corpus):
    genome = api.load_genome("neutral-grotesque")
    same = genome.with_params({"widths.scale": 1.0})
    assert same.widths == genome.widths
    assert _drawn(corpus, same) == dict(genome.widths)


def test_width_scale_scales_the_advances_and_keeps_the_stem(corpus):
    """The point of the dial: the font comes out wider and its strokes do not.

    The frame each glyph is drawn in is the drawn width, so the n's body
    grows by the white alone and its stems keep their weight.
    """
    genome = api.load_genome("neutral-grotesque")
    upm = genome.metrics["upm"]
    plain = api.build(corpus, genome, renderer="grotesque", seed=7, epoch=0,
                      glyphs=["n", "o"])
    wider_genome = genome.with_params({"widths.scale": 1.1})
    wider = api.build(corpus, wider_genome, renderer="grotesque", seed=7,
                      epoch=0, glyphs=["n", "o"])
    drawn = _drawn(corpus, wider_genome)
    for glyph in ("n", "o"):
        before = plain.font["hmtx"][glyph][0]
        after = wider.font["hmtx"][glyph][0]
        assert after > before, glyph
        frame = wider.resolved[glyph].frame
        assert frame.body_right == pytest.approx(drawn[f"{glyph}@width"] * upm)
    n_plain = [s for s in plain.resolved["n"].segments if s.role == "stem"]
    n_wider = [s for s in wider.resolved["n"].segments if s.role == "stem"]
    assert [s.style for s in n_wider] == [s.style for s in n_plain]


@pytest.mark.parametrize("name", ["neutral-grotesque", "humanist",
                                  "demo-contrast"])
@pytest.mark.parametrize("scale", [0.6, 0.7, 0.75])
def test_the_rs_arm_keeps_its_crown_at_a_narrow_width(corpus, name, scale):
    """The r's crown is stated as a share of the width and its arm's end half
    a stroke inboard of the right limit, so on a narrow r the crown's column
    reaches the end's.  The arm still rises from the stem along the stem,
    turns level at the crown and comes down to its end: the crown stands
    short of the end, and a point above both its neighbours is the
    arc's y-extreme whatever their chord says.
    """
    genome = api.load_genome(name).with_params({"widths.scale": scale})
    glyph = resolve.resolve_with_diagnostics(corpus, genome).glyphs["r"]
    (arm,) = [s for s in glyph.segments if s.parent_edge == "shoulder"]
    rise, fall = arm.centerline
    start, leaving, arriving, crown = rise
    assert leaving[0] == pytest.approx(start[0])        # leaves along the stem
    assert arriving[1] == pytest.approx(crown[1])       # level at the crown
    end = fall[-1]
    assert start[0] < crown[0] < end[0]
    assert crown[1] > end[1] > start[1]
    assert all(start[0] - 1e-9 <= x <= end[0] + 1e-9
               for cubic in arm.centerline for x, _ in cubic)


def test_the_strokes_a_width_keeps_are_read_once_per_genome(corpus, monkeypatch):
    """Counting a width's strokes resolves the whole corpus.  A caller that
    builds one glyph at a time pays that once, and so does one that moves
    `widths.scale` alone: the counts are the genome's at scale 1.
    """
    genome = api.load_genome("neutral-grotesque").with_params(
        {"weights.stem": 84.0})                     # a genome no test has read
    whole = []
    real = resolve.resolve_with_diagnostics

    def counting(corpus, genome, seed=0, *, validate="full", glyphs=None):
        if glyphs is None:
            whole.append(genome.width_scale)
        return real(corpus, genome, seed, validate=validate, glyphs=glyphs)

    monkeypatch.setattr(resolve, "resolve_with_diagnostics", counting)
    first = resolve.drawn_widths(corpus, genome.with_params({"widths.scale": 0.9}))
    for name in ("n", "o", "m"):
        resolve.drawn_genome(corpus, genome.with_params({"widths.scale": 0.9}))
    other = resolve.drawn_widths(corpus, genome.with_params({"widths.scale": 0.8}))
    assert whole == [1.0]
    assert first == resolve.drawn_widths(
        corpus, genome.with_params({"widths.scale": 0.9}))
    assert other["n@width"] < first["n@width"]
    # another genome is another reading
    resolve.drawn_widths(corpus, genome.with_params(
        {"weights.stem": 83.0, "widths.scale": 0.9}))
    assert whole == [1.0, 1.0]


def test_a_width_set_by_hand_is_stated_and_drawn_like_the_files(corpus):
    genome = api.load_genome("neutral-grotesque")
    pinned = genome.with_params({"widths.i@width": 0.12, "widths.scale": 1.5})
    assert pinned.widths["i@width"] == 0.12
    assert "i@width" not in pinned.stem_widths
    stem = genome.weights["stem"] / genome.metrics["upm"]
    # the i is one stroke
    assert _drawn(corpus, pinned)["i@width"] == pytest.approx(
        stem + 1.5 * (0.12 - stem))


def test_a_genome_file_may_state_the_scale(tmp_path):
    path = tmp_path / "probe.yaml"
    path.write_text(_genome_text("").replace(
        "widths: {n@width: 0.5}", "widths: {n@width: 0.5, scale: 2.0}"))
    genome = load_genome(path)
    assert genome.width_scale == 2.0
    assert genome.widths == {"n@width": 0.5}
    assert "widths.scale" in genome.paths()
    assert "scale" not in genome.widths


# ---------------------------------------------------------------------------
# stems(k): a width that is a multiple of the stem
# ---------------------------------------------------------------------------
#
# The rule: a width that is a multiple of the stem is stated as one, stays one
# when the stem moves, and is not a width `widths.scale` scales.

def _stems_genome(tmp_path, widths: str, weights: str = "{stem: 85, contrast: 0.9}"):
    return load_genome(_write(tmp_path, _genome_text("", weights=weights).replace(
        "widths: {n@width: 0.5}", f"widths: {widths}")))


def test_a_stems_width_is_k_stems_by_the_generators_arithmetic(tmp_path):
    """`stems(1.175)` at stem 85 is 0.0999 em -- `round(k * stem / upm, 4)`,
    exactly what the generator wrote as a number before the form existed."""
    genome = _stems_genome(tmp_path, '{n@width: 0.5, i@width: "stems(1.175)"}')
    assert genome.widths["i@width"] == 0.0999
    assert genome.stem_widths == {"i@width": 1.175}
    assert genome.widths["n@width"] == 0.5


@pytest.mark.parametrize("spelling, says", [
    ('"stem(1.175)"', "stems(<k>)"),
    ('"stems(wide)"', "takes a positive number"),
    ('"stems(-1)"', "takes a positive number"),
    ('"stems(0)"', "takes a positive number"),
    ('"1.175 stems"', "stems(<k>)"),
])
def test_a_malformed_stems_width_is_a_load_error_naming_the_width(
        tmp_path, spelling, says):
    with pytest.raises(SchemaError) as error:
        _stems_genome(tmp_path, f"{{n@width: 0.5, i@width: {spelling}}}")
    assert "widths/i@width" in str(error.value)
    assert says in str(error.value)


def test_a_stems_width_follows_the_stem(tmp_path):
    genome = _stems_genome(tmp_path, '{n@width: 0.5, i@width: "stems(1.175)"}')
    heavy = genome.with_params({"weights.stem": 119})
    assert heavy.widths["i@width"] == round(1.175 * 119 / 1000, 4)
    assert heavy.stem_widths == {"i@width": 1.175}
    assert heavy.widths["n@width"] == 0.5
    light = heavy.with_params({"weights.stem": 42.5})
    assert light.widths["i@width"] == round(1.175 * 42.5 / 1000, 4)
    assert genome.widths["i@width"] == 0.0999           # the receiver is untouched


def test_widths_scale_leaves_a_stems_width_alone(tmp_path):
    """The table holds what is stated at every scale; that the resolver does
    not scale a stems width is in test_width_scale_keeps_the_strokes_..."""
    genome = _stems_genome(tmp_path, '{n@width: 0.5, i@width: "stems(1.175)"}')
    for scale in (0.7, 1.3):
        scaled = genome.with_params({"widths.scale": scale})
        assert scaled.widths == {"n@width": 0.5, "i@width": 0.0999}
        assert scaled.stem_widths == {"i@width": 1.175}
    # ...in the file too, and under a stem that moves in the same call
    filed = _stems_genome(tmp_path,
                          '{n@width: 0.5, i@width: "stems(1.175)", scale: 2.0}')
    assert filed.widths == {"n@width": 0.5, "i@width": 0.0999}
    both = filed.with_params({"weights.stem": 119, "widths.scale": 0.5})
    assert both.widths == {"n@width": 0.5, "i@width": 0.1398}
    assert both.width_scale == 0.5


def test_a_stems_width_set_by_hand_is_the_authors_number_from_then_on(tmp_path):
    genome = _stems_genome(tmp_path, '{n@width: 0.5, i@width: "stems(1.175)"}')
    pinned = genome.with_params({"widths.i@width": 0.12})
    assert pinned.widths["i@width"] == 0.12
    assert pinned.stem_widths == {}
    assert pinned.with_params({"weights.stem": 119}).widths["i@width"] == 0.12
    # an ordinary width now: widths.scale draws it as one, from the number
    # set (test_a_width_set_by_hand_is_stated_and_drawn_like_the_files)
    assert pinned.with_params({"widths.scale": 1.5}).widths["i@width"] == 0.12


def test_describe_genome_reports_a_stems_width_as_its_em_value(tmp_path):
    genome = api.load_genome("neutral-grotesque")
    dials = {d.path: d for d in api.describe_genome(genome)}
    assert dials["widths.i@width"].kind == "stems"
    assert dials["widths.i@width"].value == 0.0999
    assert dials["widths.n@width"].kind == "widths"
    heavy = genome.with_params({"weights.stem": 119})
    assert {d.path: d for d in api.describe_genome(heavy)}[
        "widths.i@width"].value == 0.1398


@pytest.mark.parametrize("name", api.shipped_genomes())
def test_the_generator_states_every_stem_derived_width_in_stems(name):
    """`of: stem` overrides and widths read off rows in lowercase stems are
    written `stems(<k>)`; the double quote, derived from the apostrophe's
    rounded em value, stays in ems because its multiple would land 0.0001 em
    away on the sans genomes."""
    genome = api.load_genome(name)
    assert sorted(genome.stem_widths) == [
        "apostrophe@width", "colon@width", "comma@width", "grave@width", "i@width",
        "j@width", "period@width", "quotedblright@width", "quoteright@width"]
    assert "quotedbl@width" not in genome.stem_widths
