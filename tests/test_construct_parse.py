"""Construct parsing, typing and static validation.

The contract is narrow and total: **every** construct the language defines
parses into a typed model, every static rule is enforced, and nothing
resolves -- a construct whose migration batch has not landed raises
:class:`UnimplementedConstruct` naming the batch rather than producing
approximate geometry.  These tests hold all three.

The negative cases guard the structural rules: the symmetry centre is
structural and so is rejected *syntactically*, `is`/`like`, the tunable gate,
well-posedness both ways, `on` is not for endpoints, and the aperture mouth
binds the derivation.
"""

from __future__ import annotations

import textwrap
from pathlib import Path

import pytest
import yaml

from phene_type.model.constructs import BLOCK_BATCH, Mirrored
from phene_type.model.description import Corpus, ParamRegistry, Waypoint
from phene_type.model.errors import (
    SchemaError,
    ResolveError,
    UnimplementedConstruct,
)
from phene_type.model.evidence import parse_evidence
from phene_type.model.placement import parse_placement, require_domain
from phene_type.model.placement_constructs import (
    LandmarkRef,
    LevelRef,
    MirrorRef,
    OnEdge,
    LANDED_BATCH,
    STEP_QUANTUM,
    ScaledRef,
    StepOffset,
    Tunable,
    V2_BATCH,
)
from phene_type.schema.loader import genome_root, load_genome, load_letter
from phene_type.schema.validate_constructs import check_v2, unimplemented_constructs

HEADER = """\
letter: b
codepoint: 0x62
frame: {vertical: x}
width: dof(b@width)
default: plain
alternates:
  plain:
"""


def _letter(body: str, tmp_path: Path, header: str = HEADER):
    """Write one letter file and load it."""
    path = tmp_path / "letter.yaml"
    path.write_text(header + textwrap.indent(textwrap.dedent(body), " " * 4))
    return load_letter(path)


def _corpus(*letters) -> Corpus:
    return Corpus(characters={letter.letter: letter for letter in letters},
                  registry=ParamRegistry(params={}), identity={})


def _codes(diagnostics) -> set[str]:
    return {d.code for d in diagnostics}


STEM_BOWL = """\
nodes:
  stem.top:  {at: {h: left, v: ascender}}
  stem.foot: {at: {h: left, v: bottom}}
edges:
  stem: {role: stem, form: line, from: stem.top, to: stem.foot}
counters: {}
"""


# ---------------------------------------------------------------------------
# §2 -- the ten placement value forms
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("text,axis,kind,check", [
    ("centre", "h", "centre", lambda v: v.number == 0.5),
    ("solve", "v", "solve", lambda v: v.form is None),
    ("on(stem)", "h", "on", lambda v: v.form == OnEdge("stem", None)),
    ("on(eye, near: top-right)", "h", "on",
     lambda v: v.form.near.compass == "top-right"),
    ("on(loop, near: {h: 0.80, v: -0.05})", "h", "on",
     lambda v: (v.form.near.h, v.form.near.v) == (0.80, -0.05)),
    ("above(centre)", "v", "step",
     lambda v: v.form.operator == "above" and v.form.reference.kind == "centre"),
    ("below($shoulder.spring)", "v", "step",
     lambda v: v.form.reference.ref.param == "spring"),
    ("beside(centre, away: stem)", "h", "step", lambda v: v.form.away == "stem"),
    ("inboard(right)", "h", "step", lambda v: v.form.limit == "right"),
    ("mirror(start)", "h", "mirror", lambda v: v.form == MirrorRef("start")),
    ("level(waist.up)", "v", "level", lambda v: v.form == LevelRef("waist.up")),
    ("ink(0.65)", "v", "ink", lambda v: v.form.inner.number == 0.65),
    ("tunable(bar_height, 0.35)", "v", "tunable",
     lambda v: v.form.name == "bar_height" and v.form.default == 0.35),
])
def test_every_placement_form_parses(text, axis, kind, check):
    value = parse_placement(text, axis=axis, where="t")
    assert value.kind == kind and value.source == text
    assert check(value)


def test_scaled_metric_ref_is_a_mapping_form():
    value = parse_placement({"ref": "descender", "times": 0.25}, axis="v",
                            where="t")
    assert value.kind == "scaled" and value.form == ScaledRef("descender", 0.25)


def test_the_lattice_step_is_frozen_at_one_twentieth():
    """Ledger 9: 0.05 is the lattice's own quantum, not a parameter."""
    assert STEP_QUANTUM == 0.05


@pytest.mark.parametrize("text,axis,message", [
    ("inboard(top)", "h", "left"),
    ("inboard(right)", "v", "horizontal step"),
    ("above(centre)", "h", "vertical step"),
    ("beside(centre)", "h", "must state 'away:'"),
    ("level(top)", "h", "same height"),
    ("on(stem, toward: top)", "h", "unknown argument"),
    # The neutral-less form is the v2.1 spelling, and what
    # it needs is its admission citation -- the tag that keys the ledger row
    # the neutral now lives on.
    ("tunable(bar_height)", "v", "states no neutral"),
    ("tunable(bar_height, 0.35, 0.40)", "v", "names the DOF"),
    ("ink(ink(0.5))", "v", "domain-over-domain"),
    ("axis(ink(0.5))", "v", "domain-over-domain"),
    ("ink(left)", "h", "domain-longhand"),
    ("axis(centre)", "h", "domain-longhand"),
    ("ink(on(stem))", "h", "domain-over-derivation"),
    ("wobble(stem)", "h", "unknown v2 construct"),
])
def test_malformed_constructs_are_errors(text, axis, message):
    with pytest.raises(SchemaError, match=message):
        parse_placement(text, axis=axis, where="t")


@pytest.mark.parametrize("text,axis", [
    (0.42, "h"), ("tunable(bar_height, 0.35)", "v"),
    ("$shoulder.spring", "v"),
    ({"ref": "descender", "times": 0.6}, "v"),
])
def test_a_coordinate_must_name_its_domain(text, axis):
    """A bare quantity says how much, not of what.

    The parse still succeeds -- the value is a value -- and it is the
    COORDINATE gate that refuses it, which is why the same forms are still
    legal inside a wrapper, inside a `near:` hint and at a `stack:`'s gap.
    """
    value = parse_placement(text, axis=axis, where="t")
    assert value.domain == ""
    with pytest.raises(SchemaError, match="placement-without-domain"):
        require_domain(value, where="t")


@pytest.mark.parametrize("text,axis,domain", [
    ("left", "h", "ink"), ("right", "h", "ink"), ("top", "v", "ink"),
    ("bottom", "v", "ink"), ("ascender", "v", "ink"), ("descender", "v", "ink"),
    ("ink_inset(right, $classtables.spur_reach)", "h", "ink"),
    ("ink(0.9)", "h", "ink"), ("axis(tunable(bar_height, 0.35))", "v", "axis"),
    ("centre", "h", "axis"), ("inboard(right)", "h", "axis"),
    ("above(centre)", "v", "axis"), ("below(centre)", "v", "axis"),
    ("beside(centre, away: stem)", "h", "axis"),
    ("on(stem)", "h", "derived"), ("solve", "h", "derived"),
    ("level(waist)", "v", "derived"), ("along(leg)", "h", "derived"),
    ("mirror(start)", "h", "derived"),
])
def test_every_spelling_states_one_domain(text, axis, domain):
    """The table of §2: ten spellings carry their domain, two wrappers state it."""
    assert parse_placement(text, axis=axis, where="t").domain == domain


def test_axis_re_stamps_and_adds_no_mechanism():
    """`axis(x)` IS x, read on the centreline: same kind, same payload.

    This is what makes the re-spelling F7-empty -- an `axis(dof(f))` resolves
    through the code path a bare `dof(f)` resolves through.
    """
    bare = parse_placement("centre", axis="h", where="t")
    wrapped = parse_placement("axis(0.5)", axis="h", where="t")
    assert wrapped.number == bare.number == 0.5
    assert wrapped.domain == "axis" and wrapped.kind == "number"


def test_a_domain_may_re_read_a_named_limit():
    """`axis(cap_height)` is a sentence a domain-free language cannot make.

    The float test forced every value ON a limit into the ink reading; the
    domain being declared is what opens the other one.
    """
    value = parse_placement("axis(cap_height)", axis="v", where="t")
    assert value.kind == "metric" and value.metric == "cap_height"
    assert value.domain == "axis"


def test_v1_unknown_placement_error_survives_v2():
    """A typo is still a typo: bare names mean nothing without landmarks."""
    with pytest.raises(SchemaError, match="unknown placement value"):
        parse_placement("middle", axis="v", where="t")


def test_a_bare_name_is_a_landmark_only_when_declared():
    value = parse_placement("waist", axis="v", where="t",
                            landmarks=frozenset({"waist"}))
    assert value.kind == "landmark" and value.form == LandmarkRef("waist")


# ---------------------------------------------------------------------------
# the surface-syntax rule
# ---------------------------------------------------------------------------

def test_construct_argument_lists_must_be_quoted_scalars():
    """The design prints YAML that YAML cannot read; quoting is the fix.

    ``at: on(eye, near: top-right)`` dies in the scanner ("mapping values are
    not allowed here"), so the normative surface rule is: a construct
    carrying ``,`` or ``": "`` is written as a quoted string and parsed by
    PheneType, not by YAML.  Bare spellings stay legal where YAML permits them.
    """
    with pytest.raises(yaml.YAMLError):
        yaml.safe_load("at: on(eye, near: top-right)\n")
    assert yaml.safe_load('at: "on(eye, near: top-right)"\n')["at"] == \
        "on(eye, near: top-right)"
    assert yaml.safe_load("at: on(eye)\n")["at"] == "on(eye)"


# ---------------------------------------------------------------------------
# §2.1/§6.2 -- evidence tags
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("text,kind", [
    ("default", "default"),
    ('sample("terminal face centre 0.752/0.736/0.778")', "sample"),
    ('provisional("P/R bowl-widest probes -- 0b")', "provisional"),
    ("free(A_bar_centre_over_cap_height)", "free"),
    ("universal(B_upper_widest_v_over_ink_height, value: 0.75)", "universal"),
    ("universal(B_upper_widest_v_over_ink_height)", "universal"),
    ("norm(E_mid_arm_reach_over_ink_width, class: serif, value: 0.77)", "norm"),
])
def test_every_evidence_form_parses(text, kind):
    tag, = parse_evidence(text, where="t")
    assert tag.kind == kind and tag.source == text


def test_evidence_binds_value_domain_and_note():
    tag, = parse_evidence(
        'universal(B_upper_over_lower, value: 0.94, domain: right-reach, '
        'note: "right-reach = width for B: both bowls share ink-left")',
        where="t")
    assert (tag.measure, tag.value, tag.domain) == \
        ("B_upper_over_lower", 0.94, "right-reach")
    assert tag.note.startswith("right-reach = width")


def test_the_invariant_alias_is_retired_and_says_what_replaced_it():
    """The alias the migration window carried."""
    from phene_type.model.evidence import EVIDENCE_KINDS, parse_evidence

    assert "invariant" not in EVIDENCE_KINDS
    with pytest.raises(SchemaError, match="is retired"):
        parse_evidence("invariant(B_upper_over_lower, value: 0.94)", where="t")
    with pytest.raises(SchemaError, match="universal"):
        parse_evidence("invariant(B_upper_over_lower)", where="t")
    assert parse_evidence("universal(B_upper_over_lower)",
                          where="t")[0].kind == "universal"


@pytest.mark.parametrize("text,message", [
    ("norm(B_upper_widest_v_over_ink_height, class: sans/grotesque)", "must state 'value:'"),
    ("norm(E_mid_arm_reach_over_ink_width, value: 0.9)", "must state 'class:'"),
    ("norm(m, class: bauhaus, value: 0.9)", "unknown style class"),
    ('sample("")', "non-empty"),
    ("guess(m)", "unknown evidence kind"),
    ("default(m)", "takes no arguments"),
])
def test_malformed_evidence_is_an_error(text, message):
    with pytest.raises(SchemaError, match=message):
        parse_evidence(text, where="t")


def test_evidence_lists_and_per_axis_maps(tmp_path):
    letter = _letter("""\
        nodes:
          side: {at: {h: axis(0.15), v: axis(0.70),
                      evidence: {h: 'sample("bowl stops inboard 0.036-0.043")',
                                 v: default}}}
          top:  {at: {h: centre, v: top}}
        edges:
          spine: {role: spine, form: s_curve, from: side, to: top}
        counters: {}
        """, tmp_path)
    node = letter.alternates["plain"].nodes["side"]
    assert [tag.kind for tag in node.at_h.evidence] == ["sample"]
    assert [tag.kind for tag in node.at_v.evidence] == ["default"]


# ---------------------------------------------------------------------------
# §4 -- the block constructs
# ---------------------------------------------------------------------------

def test_landmarks_declare_glyph_local_names(tmp_path):
    letter = _letter("""\
        landmarks:
          waist: {v: centre,
                  evidence: 'provisional("optical-centre unification -- 0b")'}
        nodes:
          top:      {at: {h: left, v: top}}
          waist.dn: {at: {h: left, v: waist}}
        edges:
          stem: {role: stem, form: line, from: top, to: waist.dn}
        counters: {}
        """, tmp_path)
    alternate = letter.alternates["plain"]
    assert alternate.landmarks["waist"].axis == "v"
    assert alternate.landmarks["waist"].evidence[0].kind == "provisional"
    assert alternate.nodes["waist.dn"].at_v.form == LandmarkRef("waist")


def test_a_landmark_may_not_shadow_a_placement_word(tmp_path):
    with pytest.raises(SchemaError, match="already names a placement value"):
        _letter("""\
            landmarks:
              centre: {v: centre}
            edges:
              stem: {role: stem, form: line, from: a, to: b}
            counters: {}
            """, tmp_path)


def test_the_meets_band_generates_the_band(tmp_path):
    letter = _letter("""\
        nodes:
          stem.top:  {at: {h: left, v: ascender}}
          stem.foot: {at: {h: left, v: bottom}}
        edges:
          stem: {role: stem, form: line, from: stem.top, to: stem.foot}
          bowl:
            role: bowl
            form: arc
            meets: {at: 'band(stem, inset: $bowl.attach_inset)', evidence: default}
            through: [{h: right, v: centre}]
        counters:
          bowl: {type: closed, bounds: [bowl, stem]}
        """, tmp_path)
    meets = letter.alternates["plain"].edges["bowl"].sole_meets
    assert meets.band.host == "stem"
    assert meets.band.inset.ref.param == "attach_inset"
    assert meets.seat == "axis" and meets.host is None and meets.at is None
    assert meets.host_edge == "stem"


def test_symmetry_generator_with_ids_mirrored_and_unpaired(tmp_path):
    letter = _letter("""\
        symmetry:
          kind: point
          about: {h: centre, v: centre}
          maps: {spine: spine}
          overrides:
            mirror(side): {h: right,
              evidence: 'sample("the LOWER bowl reaches ink-right 0.995-0.999")'}
          evidence: 'universal(s_point_symmetry_defect, value: 0.2)'
        nodes:
          start: {at: {h: right, v: axis(0.75)}}
          end:   {at: mirror(start)}
        edges:
          spine:
            role: spine
            form: s_curve
            from: start
            to: end
            through:
              - {id: crown, h: centre, v: top}
              - {id: side, h: axis(0.15), v: axis(0.70)}
              - {h: centre, v: axis($spine.inflection), unpaired: true}
              - mirrored
        counters: {}
        """, tmp_path)
    # The generator consumes the parse at load, so
    # what survives is the expanded half -- the images, in reverse, with the
    # unpaired waypoint left alone and the override applied.
    alternate = letter.alternates["plain"]
    through = alternate.edges["spine"].through
    assert "symmetry" in alternate.expanded
    assert [getattr(item, "id", None) for item in through] == [
        "crown", "side", None, "mirror(side)", "mirror(crown)"]
    assert through[2].unpaired is True
    assert (through[3].h.source, through[3].v.source) == ("right", "0.3")
    assert (through[4].h.source, through[4].v.source) == ("centre", "0")
    assert (alternate.nodes["end"].at_h.source,
            alternate.nodes["end"].at_v.source) == ("0", "0.25")
    assert alternate.symmetry.overrides[0].target == "mirror(side)"
    assert check_v2(_corpus(letter)) == ()


def test_relations_are_closed_at_two_kinds(tmp_path):
    letter = _letter("""\
        nodes:
          top:  {at: {h: left, v: top}}
          heel: {at: {h: left, v: bottom}}
        edges:
          stem:  {role: stem, form: line, from: top, to: heel}
          upper: {role: bowl, form: arc, via: right, from: top, to: heel}
        relations:
          - {kind: width-ratio, of: upper, to: stem, value: 0.94, domain: ink,
             evidence: 'universal(B_upper_over_lower, value: 0.94,
                        domain: right-reach, note: "both bowls share ink-left")'}
          - {kind: widest-at, of: upper, v: axis(0.75),
             evidence: 'universal(B_upper_widest_v_over_ink_height, value: 0.75)'}
        counters: {}
        """, tmp_path)
    relations = letter.alternates["plain"].relations
    assert [r.kind for r in relations] == ["width-ratio", "widest-at"]
    assert relations[0].domain == "ink"
    assert relations[1].v.number == 0.75


def test_an_unknown_relation_kind_is_an_error(tmp_path):
    with pytest.raises(SchemaError, match="expected one of"):
        _letter("""\
            nodes:
              top:  {at: {h: left, v: top}}
              heel: {at: {h: left, v: bottom}}
            edges:
              stem: {role: stem, form: line, from: top, to: heel}
            relations:
              - {kind: taller-than, of: stem, evidence: default}
            counters: {}
            """, tmp_path)


def test_same_generates_an_edge_from_another(tmp_path):
    letter = _letter("""\
        edges:
          lower: {role: bowl, form: ring,
                  box: {left: left, right: right, top: axis(0.55), bottom: bottom}}
          upper:
            role: bowl
            form: ring
            box: {left: axis(0.15), right: axis(0.85), top: top, bottom: axis(0.55)}
            same: {as: lower, transform: scale, anchor: centred,
                   ratio: {value: 0.89, domain: ink,
                           evidence: ['sample("widest-row ink ratio 0.877/0.899")',
                                      'universal(eight_upper_over_lower,
                                       value: 0.95, domain: right-reach)']}}
        counters: {}
        """, tmp_path)
    same = letter.alternates["plain"].edges["upper"].same
    assert (same.as_edge, same.transform, same.anchor) == ("lower", "scale",
                                                           "centred")
    assert same.ratio_value == 0.89 and same.ratio_domain == "ink"
    assert [tag.kind for tag in same.ratio_evidence] == ["sample", "universal"]


def test_a_same_anchor_is_centred_or_an_edge(tmp_path):
    letter = _letter("""\
        edges:
          lower: {role: bowl, form: ring,
                  box: {left: left, right: right, top: axis(0.55), bottom: bottom}}
          upper:
            role: bowl
            form: ring
            box: {left: axis(0.15), right: axis(0.85), top: top, bottom: axis(0.55)}
            same: {as: lower, transform: scale, anchor: nowhere}
        counters: {}
        """, tmp_path)
    assert "same-unknown-anchor" in _codes(check_v2(_corpus(letter)))


def test_box_sides_carry_their_own_evidence(tmp_path):
    letter = _letter("""\
        edges:
          eye:
            role: loop
            form: ring
            box:
              left: inboard(left)
              right: {h: axis(0.85),
                      evidence: 'provisional("no binocular measures exist -- 0b")'}
              top: top
              bottom: {v: axis(0.40), evidence: 'provisional("same 0b probe")'}
        counters: {}
        """, tmp_path)
    box = letter.alternates["plain"].edges["eye"].box
    assert box.left.form == StepOffset("inboard", limit="left")
    assert box.right.evidence[0].kind == "provisional"
    assert box.bottom.number == 0.40


# ---------------------------------------------------------------------------
# §3.2 angle, §3.3 derive
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("value,kind,degrees", [
    ("horizontal", "horizontal", None),
    ("vertical", "vertical", None),
    (38, "degrees", 38.0),
    ("tunable(arm_angle, 38.6)", "tunable", 38.6),
])
def test_angle_forms(value, kind, degrees, tmp_path):
    letter = _letter(f"""\
        nodes:
          a: {{at: {{h: left, v: axis(0.45)}}}}
          b: {{at: {{h: solve, v: top}}}}
        edges:
          arm: {{role: arm, form: line, from: a, to: b, angle: {value!r}}}
        counters: {{}}
        """, tmp_path)
    angle = letter.alternates["plain"].edges["arm"].angle
    assert angle.kind == kind and angle.degrees == degrees


def test_derive_aperture_places_a_mouth_terminal(tmp_path):
    letter = _letter("""\
        nodes:
          bar.left: {junction: tee, at: {h: left, v: axis($crossbar.height)}}
          bar.right: {at: {h: right, v: axis($crossbar.height)}}
          end:      {at: {derive: aperture}}
        edges:
          bar:  {role: crossbar, form: line, from: bar.left, to: bar.right}
          bowl: {role: bowl, form: arc, from: end, to: bar.left,
                 through: [{h: centre, v: top}, {node: bar.left}]}
        counters:
          throat: {type: aperture, bounds: [bowl, bar], opening: [end],
                   faces: right}
        """, tmp_path)
    node = letter.alternates["plain"].nodes["end"]
    assert node.at_h.kind == "derive" and node.at_v.kind == "derive"
    assert check_v2(_corpus(letter)) == ()


def test_a_derived_mouth_must_bind_to_exactly_one_aperture(tmp_path):
    """The counter binds the derivation, so it must be unambiguous."""
    letter = _letter("""\
        nodes:
          a:   {at: {h: left, v: top}}
          end: {at: {derive: aperture}}
        edges:
          bowl: {role: bowl, form: arc, via: right, from: a, to: end}
        counters:
          closed: {type: closed, bounds: [bowl]}
        """, tmp_path)
    assert "derive-aperture-unbound" in _codes(check_v2(_corpus(letter)))


# ---------------------------------------------------------------------------
# §5 -- cross-glyph sharing (B6's falsifiable is/like rule)
# ---------------------------------------------------------------------------

D_HEADER = """\
letter: d
codepoint: 0x64
frame: {vertical: x}
width: dof(b@width)
"""


def _derived(tmp_path, body: str, name: str = "d.yaml"):
    path = tmp_path / name
    path.write_text(D_HEADER + textwrap.dedent(body))
    return load_letter(path)


def _source(tmp_path):
    return _letter(STEM_BOWL, tmp_path)


def test_construction_parses_from_transform_and_strength(tmp_path):
    letter = _derived(tmp_path, """\
        construction:
          from: b/plain
          transform: mirror-h
          strength: like
          evidence: 'provisional("b<->d skeleton mirror probe -- 0b")'
          rename: {stem.top: stem.foot}
        """)
    construction = letter.construction
    assert (construction.from_letter, construction.from_alternate) == ("b", "plain")
    assert construction.transform == "mirror-h" and construction.strength == "like"
    assert construction.rename == {"stem.top": "stem.foot"}
    assert check_v2(_corpus(_source(tmp_path), letter)) == ()


def test_is_forbids_overrides_and_like_requires_evidence_on_them(tmp_path):
    """B6: `is` asserts identity, so an override contradicts it."""
    strict = _derived(tmp_path, """\
        construction:
          from: b/plain
          transform: mirror-h
          strength: is
          overrides:
            stem.top: {v: top, evidence: default}
        """)
    assert "construction-is-with-override" in \
        _codes(check_v2(_corpus(_source(tmp_path), strict)))

    loose = _derived(tmp_path, """\
        construction:
          from: b/plain
          transform: mirror-h
          strength: like
          evidence: 'provisional("skeleton mirror probe -- 0b")'
          overrides:
            stem.top: {v: top}
        """)
    assert "override-without-evidence" in \
        _codes(check_v2(_corpus(_source(tmp_path), loose)))


def test_like_without_evidence_warns(tmp_path):
    letter = _derived(tmp_path, """\
        construction: {from: b/plain, transform: mirror-h, strength: like}
        """)
    diagnostics = check_v2(_corpus(_source(tmp_path), letter))
    assert [d.severity for d in diagnostics] == ["warning"]
    assert "construction-unevidenced" in _codes(diagnostics)


def test_construction_source_must_exist(tmp_path):
    letter = _derived(tmp_path, """\
        construction: {from: z/plain, transform: mirror-h, strength: is}
        """)
    assert "construction-unknown-source" in \
        _codes(check_v2(_corpus(_source(tmp_path), letter)))


def test_a_letter_states_alternates_or_derives_them_never_both(tmp_path):
    with pytest.raises(SchemaError, match="never both"):
        _derived(tmp_path, """\
            default: plain
            construction: {from: b/plain, transform: mirror-h, strength: is}
            alternates:
              plain:
                edges:
                  stem: {role: stem, form: line, from: a, to: b}
                counters: {}
            """)


def test_transforms_are_a_closed_set(tmp_path):
    with pytest.raises(SchemaError, match="expected one of"):
        _derived(tmp_path, """\
            construction: {from: b/plain, transform: shear, strength: like}
            """)


def test_devices_export_and_use_welds(tmp_path):
    owner_path = tmp_path / "t.yaml"
    owner_path.write_text(textwrap.dedent("""\
        letter: t
        codepoint: 0x74
        frame: {vertical: x}
        width: dof(t@width)
        default: plain
        devices:
          tail-out:
            nodes: [turn, tail.end]
            edges: [tail]
            ports: {host: turn}
        alternates:
          plain:
            nodes:
              turn:     {junction: tangent, at: {h: axis(0.20), v: axis(0.15)}}
              tail.end: {at: {h: axis(0.80), v: axis(0.05)}}
            edges:
              tail: {role: tail, form: arc, via: down, from: turn, to: tail.end}
            counters: {}
        """))
    owner = load_letter(owner_path)
    assert owner.devices["tail-out"].ports == {"host": "turn"}

    # the weld's host must actually MEET the port.
    # Before that check this consumer's stem ran `top -> foot` while the port
    # instantiates as `turn`, and the weld line described a join the graph did
    # not make -- which is the defect, reproduced below.
    consumer = _letter("""\
        nodes:
          top: {at: {h: left, v: ascender}}
        edges:
          stem: {role: stem, form: line, from: top, to: turn}
        use:
          - {device: t/tail-out, weld: {host: stem}, strength: like}
        counters: {}
        """, tmp_path)
    use, = consumer.alternates["plain"].uses
    assert (use.letter, use.device, use.weld) == ("t", "tail-out", {"host": "stem"})
    assert check_v2(_corpus(owner, consumer)) == ()

    detached = _letter("""\
        nodes:
          top: {at: {h: left, v: ascender}}
          foot: {at: {h: left, v: bottom}}
        edges:
          stem: {role: stem, form: line, from: top, to: foot}
        use:
          - {device: t/tail-out, weld: {host: stem}, strength: like}
        counters: {}
        """, tmp_path / "detached.yaml" if False else tmp_path)
    assert {d.code for d in check_v2(_corpus(owner, detached))} == {"weld-not-incident"}


def test_use_of_an_unexported_device_is_an_error(tmp_path):
    owner = _letter(STEM_BOWL, tmp_path)
    consumer_path = tmp_path / "l.yaml"
    consumer_path.write_text(textwrap.dedent("""\
        letter: l
        codepoint: 0x6c
        frame: {vertical: x}
        width: dof(i@width)
        default: plain
        alternates:
          plain:
            nodes:
              top: {at: {h: left, v: ascender}}
              foot: {at: {h: left, v: bottom}}
            edges:
              stem: {role: stem, form: line, from: top, to: foot}
            use:
              - {device: b/tail-out, weld: {host: stem}}
            counters: {}
        """))
    consumer = load_letter(consumer_path)
    assert "use-unknown-device" in _codes(check_v2(_corpus(owner, consumer)))


def test_asserts_carry_evidence_only_claims(tmp_path):
    path = tmp_path / "S.yaml"
    path.write_text(textwrap.dedent("""\
        letter: S
        codepoint: 0x53
        frame: {vertical: cap}
        width: {cluster: cap_upright}
        construction: {from: s/plain, transform: reframe(cap), strength: like,
                       evidence: 'sample("S carries its own measured facts")'}
        asserts:
          - 'universal(S_base_over_crown, value: 1.0)'
        """))
    letter = load_letter(path)
    assert letter.asserts[0].evidence.measure == "S_base_over_crown"


def test_an_assert_must_actually_claim_something(tmp_path):
    path = tmp_path / "S.yaml"
    path.write_text(textwrap.dedent("""\
        letter: S
        codepoint: 0x53
        frame: {vertical: cap}
        width: {cluster: cap_upright}
        construction: {from: s/plain, transform: reframe(cap), strength: is}
        asserts: [default]
        """))
    assert "assert-not-a-claim" in _codes(check_v2(_corpus(load_letter(path))))


# ---------------------------------------------------------------------------
# B1 -- the symmetry centre is STRUCTURAL, rejected syntactically
# ---------------------------------------------------------------------------

def _symmetric(tmp_path, about: str, end: str = "mirror(start)"):
    return _letter(f"""\
        symmetry:
          kind: point
          about: {about}
        nodes:
          start: {{at: {{h: right, v: axis(0.75)}}}}
          end:   {{at: {end}}}
        edges:
          spine: {{role: spine, form: s_curve, from: start, to: end}}
        counters: {{}}
        """, tmp_path)


@pytest.mark.parametrize("about", [
    "{h: centre, v: axis($spine.inflection)}",
    "{h: centre, v: 'axis(tunable(spine_axis, 0.52))'}",
    "{h: centre, v: axis(0.52)}",
])
def test_a_symmetry_centre_may_not_be_genome_dependent(about, tmp_path):
    """B1, the flagship fix, enforced *syntactically* as the review demands.

    Two gates say it: the generator refuses to compute an image about a
    centre that is not structural, and -- for a block with no consumer to
    refuse -- the static rule still reports it.
    """
    with pytest.raises(SchemaError, match="structural centre"):
        _symmetric(tmp_path, about)
    letter = _symmetric(tmp_path, about, end="{h: left, v: axis(0.25)}")
    assert "symmetry-centre-not-structural" in _codes(check_v2(_corpus(letter)))


def test_a_structural_centre_passes(tmp_path):
    letter = _symmetric(tmp_path, "{h: centre, v: centre}")
    assert check_v2(_corpus(letter)) == ()


def test_a_landmark_centre_is_checked_through_the_landmark(tmp_path):
    """A landmark is structural only if what it holds is (B1, recursively).

    The generator refuses it outright when the block has a consumer -- there
    is no image to compute about a centre the description does not know --
    and the static rule reports the block either way.
    """
    body = """\
        landmarks:
          waist: {v: %s}
        symmetry:
          kind: point
          about: {h: centre, v: waist}
        nodes:
          start: {at: {h: right, v: axis(0.75)}}
          %s
        edges:
          spine: {role: spine, form: s_curve, from: start, to: end}
        counters: {}
        """
    tunable = ("'axis(tunable(stem_axis, 0.80, "
               "evidence: provisional(\"j axis -- 0b\")))'")
    with pytest.raises(SchemaError, match="structural centre"):
        _letter(body % (tunable, "end:   {at: mirror(start)}"), tmp_path)
    letter = _letter(body % (tunable, "end:   {at: {h: left, v: axis(0.25)}}"), tmp_path)
    assert "symmetry-centre-not-structural" in _codes(check_v2(_corpus(letter)))
    # ...and a landmark that IS structural generates, because it resolves to one
    letter = _letter(body % ("centre", "end:   {at: mirror(start)}"), tmp_path)
    end = letter.alternates["plain"].nodes["end"]
    assert (end.at_h.source, end.at_v.source) == ("0", "0.25")


def test_mirror_needs_a_symmetry_in_scope(tmp_path):
    letter = _letter("""\
        nodes:
          start: {at: {h: right, v: axis(0.75)}}
          end:   {at: mirror(start)}
        edges:
          spine: {role: spine, form: s_curve, from: start, to: end}
        counters: {}
        """, tmp_path)
    assert "mirror-without-symmetry" in _codes(check_v2(_corpus(letter)))


def test_mirrored_terminates_the_list_and_unpaired_needs_it(tmp_path):
    """The two through-list authoring rules (§4.2).

    The generator enforces them, because it is what consumes the
    authored form: after expansion the marker is gone and there is nothing left
    for a later pass to police.
    """
    head = """\
        symmetry: {kind: mirror, axis: {h: centre}}
        nodes:
          start: {at: {h: left, v: bottom}}
          end:   {at: {h: right, v: bottom}}
        edges:
          spine:
            role: spine
            form: s_curve
            from: start
            to: end
            through:
%s
        counters: {}
        """
    with pytest.raises(SchemaError, match="terminates a through list"):
        _letter(head % ("              - mirrored\n"
                        "              - {h: centre, v: centre}"), tmp_path)
    with pytest.raises(SchemaError, match="without 'mirrored' it means nothing"):
        _letter(head % "              - {h: centre, v: axis(0.9), unpaired: true}",
                tmp_path)


def test_waypoint_ids_are_unique_within_a_alternate(tmp_path):
    letter = _letter("""\
        symmetry: {kind: mirror, axis: {h: centre}}
        nodes:
          a: {at: {h: left, v: bottom}}
          b: {at: {h: right, v: bottom}}
        edges:
          one: {role: bowl, form: arc, via: up, from: a, to: b,
                through: [{id: crest, h: centre, v: axis(0.9)}]}
          two: {role: bowl, form: arc, via: down, from: a, to: b,
                through: [{id: crest, h: centre, v: axis(0.1)}]}
        counters: {}
        """, tmp_path)
    assert "duplicate-waypoint-id" in _codes(check_v2(_corpus(letter)))


# ---------------------------------------------------------------------------
# well-posedness, the tunable gate, on's limits
# ---------------------------------------------------------------------------

def test_solve_needs_a_constraint_and_a_constraint_needs_a_solve(tmp_path):
    orphan_solve = _letter("""\
        nodes:
          a: {at: {h: left, v: axis(0.45)}}
          b: {at: {h: solve, v: top}}
        edges:
          arm: {role: arm, form: line, from: a, to: b}
        counters: {}
        """, tmp_path)
    assert "solve-without-constraint" in _codes(check_v2(_corpus(orphan_solve)))

    idle_angle = _letter("""\
        nodes:
          a: {at: {h: left, v: axis(0.45)}}
          b: {at: {h: axis(0.85), v: top}}
        edges:
          arm: {role: arm, form: line, from: a, to: b, angle: horizontal}
        counters: {}
        """, tmp_path)
    assert "constraint-without-solve-target" in _codes(check_v2(_corpus(idle_angle)))


def test_an_angle_and_a_solve_together_are_well_posed(tmp_path):
    letter = _letter("""\
        nodes:
          a: {at: {h: left, v: axis(0.45)}}
          b: {at: {h: solve, v: top}}
        edges:
          arm: {role: arm, form: line, from: a, to: b,
                angle: 'tunable(arm_angle, 38.6, evidence: free(k_arm_angle_deg))'}
        counters: {}
        """, tmp_path)
    assert check_v2(_corpus(letter)) == ()


def test_a_tunable_without_a_free_or_provisional_citation_is_an_error(tmp_path):
    """The gate has no third door."""
    letter = _letter("""\
        nodes:
          a: {at: {h: left, v: 'axis(tunable(bar_height, 0.35))'}}
          b: {at: {h: right, v: bottom}}
        edges:
          bar: {role: crossbar, form: line, from: a, to: b}
        counters: {}
        """, tmp_path)
    assert "tunable-ungated" in _codes(check_v2(_corpus(letter)))


@pytest.mark.parametrize("evidence", [
    "free(A_bar_centre_over_cap_height)",
    'provisional("w vertex spread has no wide row -- 0b")',
])
def test_both_admitted_tunable_doors_pass(evidence, tmp_path):
    letter = _letter(f"""\
        nodes:
          a: {{at: {{h: left, v: 'axis(tunable(bar_height, 0.35, evidence: {evidence}))'}}}}
          b: {{at: {{h: right, v: bottom}}}}
        edges:
          bar: {{role: crossbar, form: line, from: a, to: b}}
        counters: {{}}
        """, tmp_path)
    assert check_v2(_corpus(letter)) == ()


def test_a_node_cannot_be_on_its_own_edge(tmp_path):
    """That is the §3.1 cycle, not a derivation."""
    letter = _letter("""\
        nodes:
          a: {at: {h: left, v: top}}
          b: {at: {h: on(stem), v: bottom}}
        edges:
          stem: {role: stem, form: line, from: a, to: b}
        counters: {}
        """, tmp_path)
    assert "on-self-edge" in _codes(check_v2(_corpus(letter)))


def test_dangling_construct_references_are_errors(tmp_path):
    letter = _letter("""\
        nodes:
          a: {at: {h: left, v: top}}
          b: {at: {h: on(nowhere), v: level(ghost)}}
        edges:
          stem: {role: stem, form: line, from: a, to: b}
        counters: {}
        """, tmp_path)
    codes = _codes(check_v2(_corpus(letter)))
    assert {"on-unknown-edge", "level-unknown-node"} <= codes


def test_a_band_and_same_may_not_also_author_geometry(tmp_path):
    letter = _letter("""\
        nodes:
          a: {at: {h: left, v: top}}
          b: {at: {h: left, v: bottom}}
        edges:
          stem: {role: stem, form: line, from: a, to: b}
          bowl: {role: bowl, form: arc, via: right, from: a, to: b,
                 meets: {at: 'band(stem, inset: 0.08)'}}
          other: {role: bowl, form: arc, via: right, from: a, to: b,
                  same: {as: bowl, transform: scale}}
        counters: {}
        """, tmp_path)
    codes = _codes(check_v2(_corpus(letter)))
    assert {"meets-band-with-endpoints", "same-with-geometry"} <= codes


# ---------------------------------------------------------------------------
# `meets:` -- the one block for one member's end at a meeting
# ---------------------------------------------------------------------------

#: A K-shaped alternate: a stem the arm and the leg both meet at `joint`.
#: The corpus exercises `seat: along` with the registry default and never with
#: an authored `gap:`, and it exercises no refusal at all -- a construct's
#: unexercised branches are exactly what a parse test is for.
MEETS_HOST = """\
nodes:
  stem.top:  {at: {h: left, v: ascender}}
  stem.foot: {at: {h: left, v: bottom}}
  joint:     {junction: branch, at: {h: left, v: centre}}
  arm.end:   {at: {h: right, v: top}}
  leg.end:   {at: {h: right, v: bottom}}
edges:
  stem: {role: stem, form: line, from: stem.top, to: stem.foot,
         through: [{node: joint}]}
  arm:  {role: arm, form: line, from: joint, to: arm.end}
  leg:  {role: leg, form: line, from: joint, to: leg.end%s}
counters: {}
"""


def _meets(block: str) -> str:
    return MEETS_HOST % (",\n         meets: " + block if block else "")


def test_meets_defaults_to_the_axis_seat_and_names_its_host(tmp_path):
    """The block's shape, read back off a loaded edge."""
    letter = _letter(_meets("{at: joint, host: arm}"), tmp_path)
    meets = letter.alternates["plain"].edges["leg"].sole_meets
    assert meets.at == "joint" and meets.host == "arm"
    assert meets.host_edge == "arm"
    assert meets.seat == "axis" and meets.gap is None
    assert meets.tangent is False and meets.angle is None
    assert meets.band is None


def test_meets_takes_a_gap_only_on_an_along_seat(tmp_path):
    """`gap:` is how far ALONG the host member the end roots.

    The shipped corpus never authors one -- all three `along` sites take
    `$junction.limb_gap` by default -- so the per-site override is exercised
    here, with the refusal that keeps it on the seat it belongs to.
    """
    letter = _letter(
        _meets("{at: joint, host: arm, seat: along, gap: $junction.limb_gap}"),
        tmp_path)
    meets = letter.alternates["plain"].edges["leg"].sole_meets
    assert meets.seat == "along" and meets.gap == "$junction.limb_gap"
    with pytest.raises(SchemaError, match="meets-gap-off-a-seat"):
        _letter(_meets("{at: joint, host: arm, gap: $junction.limb_gap}"),
                tmp_path)


def test_a_limb_gap_may_not_be_a_magnitude(tmp_path):
    """The same discipline `angle:` keeps: a house quantity is named, not written."""
    with pytest.raises(SchemaError, match="gap-by-a-magnitude"):
        _letter(_meets("{at: joint, host: arm, seat: along, gap: 1.77}"),
                tmp_path)


@pytest.mark.parametrize("block,fragment", [
    ("{at: joint, seat: rail}", "meets-seat-needs-a-host"),
    ("{at: joint, seat: along}", "meets-seat-needs-a-host"),
    ("{at: joint, tangent: true}", "meets-tangent-needs-a-host"),
    ("{at: joint, host: arm, tangent: yes-please}", "meets-tangent-not-a-flag"),
    ("{at: 'band(stem, inset: 0.2)', host: stem}",
     "meets-band-names-its-own-host"),
    ("{at: 'on(stem, near: {h: left, v: centre})', host: stem}",
     "meets-at-is-not-a-locus"),
    ("{at: 'band(stem)', host: arm}", "meets-at-malformed-band"),
])
def test_the_meets_parse_refusals(tmp_path, block, fragment):
    """Every refusal the LOADER makes, by finding name.

    Each is a case where the block would say one fact twice or say nothing at
    all: a seat with no surface to sit on, a tangent with no parent, a band
    whose host is written beside the form that already names it, and the
    locus form the language cannot give a node id to.
    """
    with pytest.raises(SchemaError, match=fragment):
        _letter(_meets(block), tmp_path)


@pytest.mark.parametrize("block,code", [
    ("{at: nowhere, host: arm}", "meets-unknown-node"),
    ("{at: stem.top, host: arm}", "meets-not-my-node"),
    ("{at: joint, host: leg, seat: rail}", "meets-host-is-self"),
    ("{at: joint, host: nothing, seat: rail}", "meets-unknown-host"),
    ("{at: joint, host: arm, seat: rail, tangent: true}",
     "meets-rail-with-a-departure"),
])
def test_the_meets_static_refusals(tmp_path, block, code):
    """Every refusal the VALIDATOR makes on the node form, by finding code."""
    letter = _letter(_meets(block), tmp_path)
    assert code in _codes(check_v2(_corpus(letter)))


def test_a_rail_seat_is_refused_on_a_loop(tmp_path):
    """A closed curve's rail has an inner and an outer side, and a far
    endpoint does not choose between them."""
    letter = _letter("""\
        nodes:
          root:    {junction: branch, at: {h: right, v: centre}}
          tail.end: {at: {h: right, v: bottom}}
        edges:
          bowl: {role: bowl, form: ring, through: [{node: root}]}
          tail: {role: tail, form: line, from: root, to: tail.end,
                 meets: {at: root, host: bowl, seat: rail}}
        counters: {}
        """, tmp_path)
    assert "meets-rail-on-a-loop" in _codes(check_v2(_corpus(letter)))


def test_an_along_seat_needs_a_sibling_to_root_on(tmp_path):
    """At a degree-2 meeting the two members ARE the meeting.

    Rooting one on the other, away from the node, is rooting it on the meeting
    it just left -- so `along` is refused below degree 3.  This is also the
    rule that makes `degree()`'s own exclusion safe: a member that leaves the
    node cannot be the reason the node has too few members left.
    """
    letter = _letter("""\
        nodes:
          a: {junction: joint, at: {h: left, v: top}}
          b: {at: {h: left, v: bottom}}
          c: {at: {h: right, v: top}}
        edges:
          stem: {role: stem, form: line, from: a, to: b}
          arm:  {role: arm, form: line, from: a, to: c,
                 meets: {at: a, host: stem, seat: along}}
        counters: {}
        """, tmp_path)
    assert "meets-along-needs-a-sibling" in _codes(check_v2(_corpus(letter)))


def test_two_members_seating_on_each_other_is_a_cycle(tmp_path):
    """`roots-cycle`'s successor, covering BOTH lateral seats.

    Split across two blocks, a rail cycle and a tangent cycle are two walks in
    two functions refused at each other's nodes by name.  One block, one walk
    per graph, and a member may seat `rail` where
    another seats `along` -- which is what the retired
    `roots-at-a-confluence` forbade.
    """
    letter = _letter("""\
        nodes:
          joint:   {junction: branch, at: {h: left, v: centre}}
          stem.top: {at: {h: left, v: ascender}}
          stem.foot: {at: {h: left, v: bottom}}
          arm.end: {at: {h: right, v: top}}
          leg.end: {at: {h: right, v: bottom}}
        edges:
          stem: {role: stem, form: line, from: stem.top, to: stem.foot,
                 through: [{node: joint}]}
          arm:  {role: arm, form: line, from: joint, to: arm.end,
                 meets: {at: joint, host: leg, seat: along}}
          leg:  {role: leg, form: line, from: joint, to: leg.end,
                 meets: {at: joint, host: arm, seat: along}}
        counters: {}
        """, tmp_path)
    assert "meets-seat-cycle" in _codes(check_v2(_corpus(letter)))


def test_a_band_places_both_ends_so_it_states_no_seat_and_no_departure(tmp_path):
    """The band form's own two refusals."""
    body = """\
        nodes:
          stem.top:  {at: {h: left, v: ascender}}
          stem.foot: {at: {h: left, v: bottom}}
        edges:
          stem: {role: stem, form: line, from: stem.top, to: stem.foot}
          bowl:
            role: bowl
            form: arc
            meets: {at: 'band(stem, inset: $bowl.attach_inset)'%s}
            through: [{h: right, v: centre}]
        counters:
          bowl: {type: closed, bounds: [bowl, stem]}
        """
    seated = _letter(body % ", seat: rail", tmp_path)
    assert "meets-band-seat" in _codes(check_v2(_corpus(seated)))
    departing = _letter(body % ", tangent: true", tmp_path)
    assert "meets-band-with-a-departure" in _codes(check_v2(_corpus(departing)))


@pytest.mark.parametrize("retired,replacement", [
    ("attach: {to: stem, band: $bowl.attach_inset}", "band("),
    ("springs: {at: joint, from: arm, by: tangent}", "tangent: true"),
    ("departs: {at: joint, by: $bowl.joint_departure}", "angle:"),
    ("roots: {at: joint, from: arm}", "seat: rail"),
])
def test_the_retired_blocks_are_refused_by_name_and_say_where_the_fact_went(
        tmp_path, retired, replacement):
    """A corpus in the old grammar is an old file, not a typo.

    So the loader names the block, says it is retired, cites the rule, and
    prints the sentence that says it in the new grammar -- rather than letting
    it fall out of the unknown-key rule with "unexpected key 'roots'".
    """
    key = retired.split(":", 1)[0]
    with pytest.raises(SchemaError) as excinfo:
        _letter(MEETS_HOST % (",\n         " + retired), tmp_path)
    message = str(excinfo.value)
    assert f"`{key}:` is retired" in message
    assert "GR-5" in message and "`meets:`" in message
    assert replacement in message


def test_confluence_is_not_a_junction_kind(tmp_path):
    """The kind is off the enumeration, and the refusal names the eight left.

    Seven until Phase 8 batch 6 added `star`, the asterisk's five-or-more
    strokes at one point.
    """
    from phene_type.schema.loader import JUNCTION_KINDS

    assert "confluence" not in JUNCTION_KINDS
    assert set(JUNCTION_KINDS) == {"apex", "branch", "cross", "joint",
                                   "star", "tangent", "tee", "vertex"}
    with pytest.raises(SchemaError, match="confluence"):
        _letter(MEETS_HOST.replace("junction: branch", "junction: confluence")
                % "", tmp_path)


# ---------------------------------------------------------------------------
# the batch gate: parses, validates, does not resolve
# ---------------------------------------------------------------------------

def test_every_construct_names_the_batch_that_will_resolve_it(tmp_path):
    letter = _letter("""\
        landmarks:
          waist: {v: centre}
        nodes:
          a: {at: {h: left, v: top}}
          b: {at: {h: left, v: waist}}
        edges:
          stem: {role: stem, form: line, from: a, to: b}
        counters: {}
        """, tmp_path)
    pending = unimplemented_constructs(letter, letter.alternates["plain"])
    # landmarks: resolve at batch 2, which has landed, so nothing is pending
    assert pending == () and LANDED_BATCH >= 2
    assert BLOCK_BATCH["landmarks"] == 2


def test_resolving_an_unimplemented_construct_names_its_batch(tmp_path,
                                                              monkeypatch):
    """A construct above :data:`LANDED_BATCH` refuses, naming the batch it waits for.

    Every v2 construct has landed as of batch 8, so there is no longer a real
    file that trips this gate -- which is the migration finishing, not the gate
    rotting.  The mechanism is still the thing that must hold for any
    construct added later, so it is exercised by winding LANDED_BATCH back one
    notch and asserting that ``tunable`` -- batch 8's own construct -- refuses
    with its batch named, exactly as it did before batch 8 landed.
    """
    import phene_type.schema.validate_constructs as V2

    from phene_type.resolver.resolve import _check_v2_batches

    letter = _letter("""\
        nodes:
          a: {at: {h: left, v: top}}
          b: {at: {h: left, v: "axis(tunable(foot, 0.0))"}}
        edges:
          stem: {role: stem, form: line, from: a, to: b}
        counters: {}
        """, tmp_path)
    # ...and with batch 8 landed it does NOT refuse: the gate opens exactly
    # once, for exactly the batch that built the construct.
    _check_v2_batches("b", letter, letter.alternates["plain"])
    assert V2_BATCH["tunable"] == 8 <= LANDED_BATCH
    monkeypatch.setattr(V2, "LANDED_BATCH", 7)
    with pytest.raises(UnimplementedConstruct) as caught:
        _check_v2_batches("b", letter, letter.alternates["plain"])
    assert caught.value.batch == V2_BATCH["tunable"] == 8
    assert "batch 8" in str(caught.value)
    assert isinstance(caught.value, ResolveError)


def test_a_landed_construct_no_longer_refuses(tmp_path):
    """The other half of the gate: batch 1's own constructs resolve (§3.1)."""
    from phene_type.resolver.resolve import _check_v2_batches

    letter = _letter("""\
        nodes:
          a: {at: {h: left, v: top}}
          b: {at: {h: on(other), v: bottom}}
          c: {at: {h: right, v: top}}
        edges:
          stem: {role: stem, form: line, from: a, to: b}
          other: {role: bowl, form: arc, via: right, from: a, to: c,
                  through: [{node: b}]}
        counters: {}
        """, tmp_path)
    assert LANDED_BATCH >= V2_BATCH["on"]
    _check_v2_batches("b", letter, letter.alternates["plain"])


def test_the_batch_table_covers_every_v2_placement_kind():
    """No construct may parse without an owning batch.

    Batch 20 holds the two displacement constructs: ``offset`` (a
    displacement from the enclosing symmetry's axis) and ``along`` (an
    endpoint on the carrier line of its own line edge).  Batch 21 holds
    ``norm``: ``observed`` of a ``norm`` ledger row carries the row's class
    columns to the resolver instead of refusing, and the kind takes an owning
    batch like every other construct (§1.4).  Batch 23 holds ``crossing``, the
    node a letter that crosses ITSELF needs so that the counter the crossing
    closes has a boundary to walk -- the one placement derived after the
    centrelines are finished rather than before.
    """
    assert set(V2_BATCH) == {"centre", "on", "solve", "level", "step", "scaled",
                             "landmark", "ink", "ink_inset", "derive", "mirror",
                             "tunable", "offset", "along", "norm", "around",
                             "crossing"}
    assert V2_BATCH["offset"] == V2_BATCH["along"] == 20 <= LANDED_BATCH
    assert V2_BATCH["norm"] == 21 <= LANDED_BATCH
    assert V2_BATCH["crossing"] == 23 <= LANDED_BATCH
    # `around` is the one kind the CORPUS never spells.  `meets: around:`
    # spells it and the loader writes it onto the node it places, the way the
    # band form writes `on(<host>)` onto the two it generates -- so it is in
    # the batch table (the resolver has semantics for it) and absent from
    # `parse_placement`'s heads.
    assert V2_BATCH["around"] == 22 <= LANDED_BATCH


# ---------------------------------------------------------------------------
# §6.3 -- the genome class field (B2)
# ---------------------------------------------------------------------------

# `reference-fit` is retired.  A genome declares the TWO AXES and the
# class is derived, so the table states the axes and the class it must
# produce -- which is the whole of what the split has to preserve.
SHIPPED_AXES = {
    "neutral-grotesque": (False, "grotesque", "sans/grotesque"),
    "test-double-storey": (False, "grotesque", "sans/grotesque"),
    "test-single-storey": (False, "grotesque", "sans/grotesque"),
    "humanist": (False, "humanist", "sans/humanist"),
}


@pytest.mark.parametrize("name,axes", sorted(SHIPPED_AXES.items()))
def test_every_shipped_genome_declares_both_axes(name, axes):
    serif, style, style_class = axes
    genome = load_genome(genome_root() / f"{name}.yaml")
    assert (genome.serif, genome.style) == (serif, style)
    assert genome.style_class == style_class   # DERIVED, declared nowhere
    assert genome.renderer == "grotesque"      # orthogonal to both axes


def test_both_axes_are_required(tmp_path):
    """NOMENCLATURE Phase 4: a genome declares TWO axes, and both are required.

    Neither derives the other: a class is derived FROM the pair, never a
    field one of them can stand in for.
    """
    text = (genome_root() / "neutral-grotesque.yaml").read_text()
    path = tmp_path / "axisless.yaml"
    path.write_text(text.replace("serif: false\n", ""))
    with pytest.raises(SchemaError, match=r"missing required key\(s\) \['serif'\]"):
        load_genome(path)
    path.write_text(text.replace("style: grotesque\n", ""))
    with pytest.raises(SchemaError, match=r"missing required key\(s\) \['style'\]"):
        load_genome(path)


def test_an_unknown_style_is_an_error(tmp_path):
    text = (genome_root() / "neutral-grotesque.yaml").read_text()
    path = tmp_path / "bad.yaml"
    path.write_text(text.replace("style: grotesque", "style: bauhaus"))
    with pytest.raises(SchemaError, match="expected one of"):
        load_genome(path)


def test_a_style_from_the_other_axis_is_an_error(tmp_path):
    """The two axes are independent FIELDS, not independent VALUES.

    A sans that claims a serif's style is a taxonomy error, and the loader
    says which side the style belongs to rather than deriving a class from a
    pair that cannot exist.
    """
    text = (genome_root() / "neutral-grotesque.yaml").read_text()
    path = tmp_path / "crossed.yaml"
    path.write_text(text.replace("style: grotesque", "style: slab"))
    with pytest.raises(SchemaError, match="is not a style of a sans"):
        load_genome(path)


# ---------------------------------------------------------------------------
# §6.4 -- classtables, with §6.3's error-not-silence fallback
# ---------------------------------------------------------------------------

def _registry(tmp_path, body: str):
    from phene_type.schema.loader import load_registry

    path = tmp_path / "params.yaml"
    path.write_text(textwrap.dedent(body))
    return load_registry(path)


CLASSTABLES = """\
bowl:
  attach_inset: {stage: shape, type: number,
                 doc: "the b-family band"}
classtables:
  mid_arm_reach:
    stage: shape
    doc: "E/F middle arm reach over width"
    rows: {sans/grotesque: 0.89, sans/humanist: 0.90, sans/geometric: 0.91, serif: 0.77}
    evidence: 'norm(E_mid_arm_reach_over_ink_width, class: serif, value: 0.77)'
"""


def test_classtables_load_beside_the_role_registry(tmp_path):
    registry = _registry(tmp_path, CLASSTABLES)
    assert registry.has("bowl", "attach_inset")
    table = registry.classtables["mid_arm_reach"]
    assert table.rows["serif"] == 0.77
    assert table.evidence[0].style_class == "serif"


def test_a_missing_class_row_is_an_error_never_a_grand_mean(tmp_path):
    """§6.3's fallback rule: error, not silence."""
    registry = _registry(tmp_path, """\
        classtables:
          aperture_neutral:
            stage: shape
            rows: {sans/grotesque: 0.172, sans/humanist: 0.266}
        """)
    assert registry.class_value("aperture_neutral", "sans/humanist") == 0.266
    with pytest.raises(ResolveError, match="no row for class 'serif'"):
        registry.class_value("aperture_neutral", "serif")
    with pytest.raises(ResolveError, match="unknown class table"):
        registry.class_value("nonexistent", "serif")


def test_an_unknown_style_class_row_is_an_error(tmp_path):
    with pytest.raises(SchemaError, match="unknown style class"):
        _registry(tmp_path, """\
            classtables:
              t: {stage: shape, rows: {bauhaus: 0.1}}
            """)


def _shipped_registry():
    """The shipped registry, loaded with the ledger in hand.

    A class table states no ``rows:`` any more -- its columns are a ledger
    ``norm`` row reached through the binding table -- so the registry cannot
    load without the pair, which is what ``load_corpus`` supplies.
    """
    from phene_type.schema.bindings import load_bindings
    from phene_type.schema.loader import (bindings_path, corpus_root,
                                          ledger_path, load_registry)
    from phene_type.schema.observed import load_observations

    return load_registry(corpus_root() / "params.yaml",
                         load_bindings(bindings_path()),
                         load_observations(ledger_path()))


def test_the_shipped_registry_still_loads(tmp_path):
    registry = _shipped_registry()
    assert registry.has("shoulder", "spring")
    # the §6.4 additions, and the class table the class field forced into
    # existence.  `aperture_neutral` is NOT among them: the population
    # demoted its bound row from BANDED to FREE, which withdrew the evidence
    # a classtable needs, and the quantity is a tunable on e's aperture
    # counter instead.
    assert sorted(registry.classtables) == ["crown_step", "spur_reach"]
    assert registry.has("bowl", "attach_inset")
    assert registry.has("positions", "optical_centre")
    # `tittle.gap` and `tittle.size` are GONE.  They were one registry seed
    # read by four marks; all four quantities were measured and found
    # different, so they are split into per-feature DOFs on the descriptions
    # themselves.
    # What the registry keeps is the dot DEVICE's own property, which is not a
    # size: its form.
    assert not registry.has("tittle", "gap")
    assert not registry.has("tittle", "size")
    assert registry.has("dot", "shape")
    # and it states no VALUE.  `square` is the base genome's, because a
    # choice between two forms is style; what the registry declares is that
    # the freedom exists and which two words it may take.
    spec = registry.params["dot"]["shape"]
    assert spec.type == "enum" and spec.values == ("square", "round")
    assert not hasattr(spec, "default")
    from phene_type.schema.loader import base_params
    assert base_params()["dot"]["shape"] == "square"


# ---------------------------------------------------------------------------
# the registry declares, the base genome states, the ledger observes
# ---------------------------------------------------------------------------

def test_the_base_genome_states_a_value_for_every_registry_name():
    """The fallback did not move to a new home, it RETIRED."""
    from phene_type.schema.loader import (base_genome_path, corpus_root,
                                          load_base_params)
    from phene_type.schema.bindings import load_bindings
    from phene_type.schema.loader import (bindings_path, ledger_path,
                                          load_registry)
    from phene_type.schema.observed import load_observations

    registry = load_registry(corpus_root() / "params.yaml",
                             load_bindings(bindings_path()),
                             load_observations(ledger_path()))
    base = load_base_params(base_genome_path(), registry)
    assert {(role, name) for role, entries in registry.params.items()
            for name in entries} == {(role, name)
                                     for role, entries in base.items()
                                     for name in entries}


def test_a_registry_name_the_base_genome_leaves_out_is_a_load_error(tmp_path):
    from phene_type.schema.loader import (base_genome_path, corpus_root,
                                          load_base_params, load_registry)
    from phene_type.schema.bindings import load_bindings
    from phene_type.schema.loader import bindings_path, ledger_path
    from phene_type.schema.observed import load_observations

    registry = load_registry(corpus_root() / "params.yaml",
                             load_bindings(bindings_path()),
                             load_observations(ledger_path()))
    text = base_genome_path().read_text()
    path = tmp_path / "base.yaml"
    path.write_text(text.replace("    squareness: 0.08\n", "", 1))
    with pytest.raises(SchemaError, match="states no value for them"):
        load_base_params(path, registry)


def test_a_base_value_the_registry_does_not_declare_is_a_load_error(tmp_path):
    from phene_type.schema.loader import (base_genome_path, corpus_root,
                                          load_base_params, load_registry)
    from phene_type.schema.bindings import load_bindings
    from phene_type.schema.loader import bindings_path, ledger_path
    from phene_type.schema.observed import load_observations

    registry = load_registry(corpus_root() / "params.yaml",
                             load_bindings(bindings_path()),
                             load_observations(ledger_path()))
    text = base_genome_path().read_text()
    path = tmp_path / "base.yaml"
    path.write_text(text.replace("  bowl:\n", "  bowl:\n    nonesuch: 1.0\n", 1))
    with pytest.raises(SchemaError, match="not in the parameter registry"):
        load_base_params(path, registry)


def test_a_class_table_reads_its_columns_from_the_bound_norm_row():
    """`rows:` left the registry; the ledger row IS the table."""
    from phene_type.schema.loader import load_corpus

    corpus = load_corpus()
    ledger = corpus.observations
    for table, key in (("crown_step", "b_crown_offset_over_ink_width"),
                       ("spur_reach", "a_stem_inset_over_ink_width")):
        binding = corpus.bindings.get(table)
        assert binding is not None and binding.form == "measured"
        assert binding.by_class
        assert binding.row_for(None, where="t") == key
        row = ledger.get(key)
        assert row.kind == "norm"
        assert corpus.registry.classtables[table].rows == {
            klass: float(value) for klass, value in row.columns.items()}


def test_a_class_table_with_no_rows_and_no_binding_is_a_load_error(tmp_path):
    from phene_type.schema.loader import load_registry

    path = tmp_path / "params.yaml"
    path.write_text("classtables:\n  orphan:\n    stage: shape\n")
    with pytest.raises(SchemaError, match="no binding has no number"):
        load_registry(path)


# ---------------------------------------------------------------------------
# §8 -- the design's own worked re-descriptions, parsed end to end
# ---------------------------------------------------------------------------

WORKED = {
    "b": """\
letter: b
codepoint: 0x62
frame: {vertical: x}
width: dof(b@width)
default: plain
alternates:
  plain:
    nodes:
      stem.top:  {at: {h: left, v: ascender}}
      stem.foot: {at: {h: left, v: bottom}}
    edges:
      stem:
        role: stem
        form: line
        from: stem.top
        to: stem.foot
      bowl:
        role: bowl
        form: arc
        meets: {at: 'band(stem, inset: $bowl.attach_inset)', evidence: default}
        through:
          - {h: "beside(centre, away: stem)", v: top}
          - {h: right, v: centre}
          - {h: "beside(centre, away: stem)", v: bottom}
    counters:
      bowl: {type: closed, bounds: [bowl, stem]}
""",
    "A": """\
letter: A
codepoint: 0x41
frame: {vertical: cap}
width: dof(A@width)
default: plain
alternates:
  plain:
    symmetry:
      kind: mirror
      axis: {h: centre}
      maps: {down: up}
      generates: {se: sw, bar.r: bar.l}
      evidence: "universal(A_apex_centre_over_ink_width, value: 0.50)"
    nodes:
      peak:  {junction: apex, at: {h: centre, v: top}}
      sw:    {at: {h: left, v: bottom}}
      bar.l: {junction: tee,
              at: {h: on(down),
                   v: "axis(tunable(bar_height, 0.35,
                       evidence: free(A_bar_centre_over_cap_height)))"}}
    edges:
      down: {role: arm, form: line, from: peak, to: sw, through: [{node: bar.l}]}
      up:   {role: leg, form: line, from: peak, to: se, through: [{node: bar.r}]}
      bar:  {role: crossbar, form: line, from: bar.l, to: bar.r}
    counters:
      eye:   {type: closed, bounds: [down, up, bar]}
      lower: {type: open, bounds: [down, up, bar], opening: [sw, se], faces: down}
""",
    "B": """\
letter: B
codepoint: 0x42
frame: {vertical: cap}
width: {cluster: cap_upright}
default: plain
alternates:
  plain:
    landmarks:
      waist: {v: centre,
              evidence: "provisional(\\"optical-centre unification -- 0b\\")"}
    nodes:
      top:      {junction: joint, at: {h: left, v: top}}
      heel:     {junction: joint, at: {h: left, v: bottom}}
      waist.up: {junction: branch, at: {h: on(stem), v: above(waist)}}
      waist.dn: {junction: branch, at: {h: on(stem), v: waist}}
    edges:
      stem:
        role: stem
        form: line
        from: top
        to: heel
        through: [{node: waist.up}, {node: waist.dn}]
      upper:
        role: bowl
        form: arc
        from: top
        to: waist.up
        through:
          - {h: "beside(centre, away: stem)", v: top}
          - {h: solve, v: axis(0.75),
             evidence: "universal(B_upper_widest_v_over_ink_height, value: 0.75)"}
          - {h: "beside(centre, away: stem)", v: level(waist.up)}
      lower:
        role: bowl
        form: arc
        from: waist.dn
        to: heel
        through:
          - {h: "beside(centre, away: stem)", v: level(waist.dn)}
          - {h: right, v: axis(0.30),
             evidence: "universal(B_lower_widest_v_over_ink_height, value: 0.30)"}
          - {h: "beside(centre, away: stem)", v: bottom}
    relations:
      - {kind: width-ratio, of: upper, to: lower, value: 0.94, domain: ink,
         evidence: "universal(B_upper_over_lower, value: 0.94,
                    domain: right-reach,
                    note: \\"right-reach = width for B: both bowls share ink-left\\")"}
    counters:
      eye:   {type: closed, bounds: [stem, upper]}
      belly: {type: closed, bounds: [stem, lower]}
""",
    "eight": """\
letter: eight
codepoint: 0x38
frame: {vertical: cap}
width: dof(E@width)
default: plain
alternates:
  plain:
    landmarks:
      waist: {v: above(centre),
              evidence: "sample(\\"waist at 0.547/0.545/0.520 -- just above middle\\")"}
    edges:
      lower: {role: bowl, form: ring,
              box: {left: left, right: right, top: waist, bottom: bottom}}
      upper:
        role: bowl
        form: ring
        box: {left: axis(0.15), right: axis(0.85), top: top, bottom: waist}
        same: {as: lower, transform: scale, anchor: centred,
               ratio: {value: 0.89, domain: ink,
                       evidence: ["sample(\\"widest-row ink ratio 0.877/0.899/0.893\\")",
                                  "universal(eight_upper_over_lower, value: 0.95,
                                   domain: right-reach,
                                   note: \\"implied by width 0.89 + centring\\")"]}}
    counters:
      eye:   {type: closed, bounds: [upper]}
      belly: {type: closed, bounds: [lower]}
""",
    "g": """\
letter: g
codepoint: 0x67
frame: {vertical: x}
width: dof(b@width)
default: double_storey
alternates:
  double_storey:
    tags: [double_storey]
    nodes:
      ear.root:  {junction: tee, at: "on(eye, near: top-right)"}
      ear.end:   {at: {h: right, v: top, evidence: default}}
      link.top:  {junction: branch, at: "on(eye, near: bottom)"}
      link.foot: {junction: branch, at: "on(loop, near: {h: 0.80, v: -0.05})"}
    edges:
      eye:
        role: bowl
        form: ring
        box: {left: inboard(left),
              right: {h: axis(0.85),
                      evidence: "provisional(\\"no binocular measures exist -- 0b\\")"},
              top: top,
              bottom: {v: axis(0.40), evidence: "provisional(\\"same 0b probe\\")"}}
        through: [{node: ear.root}, {node: link.top}]
      ear: {role: ear, form: line, from: ear.root, to: ear.end}
      link:
        role: link
        form: arc
        via: right
        from: link.top
        to: link.foot
      loop:
        role: loop
        form: ring
        box: {left: left, right: right, top: bottom, bottom: descender}
        through: [{node: link.foot}]
    counters:
      eye:  {type: closed, bounds: [eye]}
      loop: {type: closed, bounds: [loop]}
""",
    "e": """\
letter: e
codepoint: 0x65
frame: {vertical: x}
width: dof(n@width)
default: plain
alternates:
  plain:
    nodes:
      bar.left:  {junction: tee,    at: {h: left, v: axis($crossbar.height)}}
      bar.right: {junction: joint, at: {h: right, v: axis($crossbar.height)}}
      end:       {at: {derive: aperture}}
    edges:
      bar: {role: crossbar, form: line, from: bar.left, to: bar.right}
      bowl:
        role: bowl
        form: arc
        from: bar.right
        to: end
        through:
          - {h: centre, v: top}
          - {node: bar.left}
          - {h: centre, v: bottom}
    counters:
      eye:    {type: closed, bounds: [bowl, bar]}
      throat: {type: aperture, bounds: [bowl, bar], opening: [end], faces: right}
""",
}


@pytest.fixture()
def worked(tmp_path):
    def build(name: str):
        path = tmp_path / f"{name}.yaml"
        path.write_text(WORKED[name])
        return load_letter(path)
    return build


def test_worked_b_absorbs_its_anchors(worked):
    """§8.4: two undocumented anchors become one registry band and one step."""
    letter = worked("b")
    bowl = letter.alternates["plain"].edges["bowl"]
    assert bowl.sole_meets.band.host == "stem"
    steps = [item for item in bowl.through
             if isinstance(item, Waypoint) and item.h.kind == "step"]
    assert len(steps) == 2
    assert all(item.h.form.away == "stem" for item in steps)
    assert check_v2(_corpus(letter)) == ()


def test_worked_A_is_a_generator_a_derivation_and_a_tunable(worked):
    """§8.9: the two 'forced' tees become mechanism and 0.35 stops claiming."""
    letter = worked("A")
    alternate = letter.alternates["plain"]
    assert alternate.symmetry.kind == "mirror"
    assert alternate.symmetry.generates == {"se": "sw", "bar.r": "bar.l"}
    assert alternate.symmetry.evidence[0].measure == "A_apex_centre_over_ink_width"
    assert alternate.nodes["bar.l"].at_h.form == OnEdge("down", None)
    tunable = alternate.nodes["bar.l"].at_v.form
    assert isinstance(tunable, Tunable) and tunable.default == 0.35
    assert tunable.evidence[0].kind == "free"
    assert check_v2(_corpus(letter)) == ()


def test_worked_B_carries_a_landmark_a_relation_and_three_invariants(worked):
    """§8.5: Rule-Zero reference forms, and every literal invariant-bound."""
    letter = worked("B")
    alternate = letter.alternates["plain"]
    assert alternate.landmarks["waist"].value.kind == "centre"
    assert alternate.nodes["waist.up"].at_v.form.operator == "above"
    assert alternate.nodes["waist.dn"].at_v.form == LandmarkRef("waist")
    levels = [item for edge in alternate.edges.values() for item in edge.through
              if isinstance(item, Waypoint) and item.v.kind == "level"]
    assert [item.v.form for item in levels] == [LevelRef("waist.up"),
                                                LevelRef("waist.dn")]
    relation, = alternate.relations
    assert relation.domain == "ink" and relation.evidence[0].domain == "right-reach"
    assert check_v2(_corpus(letter)) == ()


def test_worked_eight_states_one_ratio_in_two_domains(worked):
    """§8.6: four literals become one measured class fact, cited both ways."""
    letter = worked("eight")
    upper = letter.alternates["plain"].edges["upper"]
    assert upper.same.ratio_value == 0.89 and upper.same.ratio_domain == "ink"
    kinds = [tag.kind for tag in upper.same.ratio_evidence]
    assert kinds == ["sample", "universal"]
    assert upper.same.ratio_evidence[1].note.startswith("implied by width")
    assert check_v2(_corpus(letter)) == ()


def test_worked_g_binocular_names_its_unknowns(worked):
    """§8.8: four hints become on(), and the two unknowns say they are unknown."""
    letter = worked("g")
    alternate = letter.alternates["double_storey"]
    assert alternate.nodes["ear.root"].at_h.form.near.compass == "top-right"
    assert alternate.nodes["link.foot"].at_h.form.near.h == 0.80
    box = alternate.edges["eye"].box
    assert box.left.form == StepOffset("inboard", limit="left")
    assert [tag.kind for tag in box.right.evidence] == ["provisional"]
    assert [tag.kind for tag in box.bottom.evidence] == ["provisional"]
    assert check_v2(_corpus(letter)) == ()


def test_worked_e_changes_exactly_one_line(worked):
    """§8.1: the flagged glyph -- 2 literals to 0, by derivation."""
    letter = worked("e")
    alternate = letter.alternates["plain"]
    assert alternate.nodes["end"].at_h.kind == "derive"
    assert check_v2(_corpus(letter)) == ()


@pytest.mark.parametrize("name", sorted(WORKED))
def test_the_worked_examples_validate_without_false_errors(name, worked, tmp_path):
    """A v2 file must not be reported broken for lacking its own expansion.

    ``meets:``'s band, ``symmetry: generates:``, ``same:`` and ``use:`` create nodes
    and edges the v1 graph rules would otherwise miss.  Until those expansions
    land, the validator defers the structural rules with one warning instead of
    reporting the absent expansion as a defect.
    """
    from phene_type.schema.validate import validate
    from phene_type.schema.validate_constructs import pending_expansion

    letter = worked(name)
    # the shipped registry's class tables read their columns from the
    # ledger, so it needs the ledger in hand to load.
    corpus = Corpus(characters={letter.letter: letter},
                    registry=_shipped_registry(), identity={})
    diagnostics = validate(corpus)
    # identity.yaml is a corpus file, and this fixture corpus is one letter.
    errors = [d for d in diagnostics
              if d.severity == "error" and d.code != "missing-identity-row"]
    assert errors == []
    alternate = letter.alternates[letter.default]
    if pending_expansion(alternate):
        assert "v2-expansion-deferred" in _codes(diagnostics)


# ---------------------------------------------------------------------------
# `terminals:` -- the block for one stroke END
# ---------------------------------------------------------------------------

#: A letter with two free ends and one degree-2 joint, so both halves of the
#: block have somewhere legal to go and every refusal has a site.
GR6_BODY = """\
nodes:
  stem.top:  {junction: joint, at: {h: left, v: top}}
  stem.foot: {at: {h: left, v: bottom}}
  arm.end:   {at: {h: right, v: top}}
edges:
  stem: {role: stem, form: line, from: stem.top, to: stem.foot}
  arm:  {role: arm, form: line, from: stem.top, to: arm.end}
counters: {}
"""


def test_the_block_reads_back_off_the_alternate(tmp_path):
    """The two halves of one entry, typed, on the alternate that declares it."""
    letter = _letter(GR6_BODY + """\
terminals:
  arm.end:  {finish: {plane: on(x_height)}}
  stem.top: {stop: true}
""", tmp_path)
    terminals = letter.alternates["plain"].terminals
    assert sorted(terminals) == ["arm.end", "stem.top"]
    finish = terminals["arm.end"].finish
    assert (finish.plane, finish.line) == ("on", "x_height")
    assert finish.reference == "horizontal" and finish.source == "on(x_height)"
    assert terminals["arm.end"].stop is False
    assert terminals["stem.top"].stop is True
    assert terminals["stem.top"].finish is None


@pytest.mark.parametrize("node,plane,reference", [
    ("arm.end", "auto", "auto"),
    ("stem.foot", "on(baseline)", "horizontal"),
    ("arm.end", "on(cap_height)", "horizontal"),
    ("arm.end", "vertical", "vertical"),
    ("arm.end", "cross-stroke", "perpendicular"),
])
def test_every_plane_word_resolves_to_a_plane_the_chain_can_produce(
        node, plane, reference, tmp_path):
    """The vocabulary is a re-spelling of §5.2's own closed set, and no more."""
    header = HEADER.replace("vertical: x", "vertical: cap")
    letter = _letter(GR6_BODY + f"""\
terminals:
  {node}: {{finish: {{plane: {plane}}}}}
""", tmp_path, header)
    assert letter.alternates["plain"].terminals[node].finish.reference \
        == reference


@pytest.mark.parametrize("plane,says", [
    ("horizontal", "on(baseline)"),
    ("perpendicular", "cross-stroke"),
])
def test_the_two_refused_planes_name_what_to_write_instead(plane, says,
                                                               tmp_path):
    """Refused BY NAME: a corpus writing one of them is not making a typo."""
    with pytest.raises(SchemaError) as excinfo:
        _letter(GR6_BODY + f"""\
terminals:
  arm.end: {{finish: {{plane: {plane}}}}}
""", tmp_path)
    assert says in str(excinfo.value)


def test_a_plane_must_name_a_metric_line(tmp_path):
    with pytest.raises(SchemaError, match="names no metric line"):
        _letter(GR6_BODY + """\
terminals:
  arm.end: {finish: {plane: on(waist)}}
""", tmp_path)


def test_an_unknown_plane_word_is_refused(tmp_path):
    with pytest.raises(SchemaError, match="unknown plane"):
        _letter(GR6_BODY + """\
terminals:
  arm.end: {finish: {plane: square}}
""", tmp_path)


def test_the_entry_must_name_a_node(tmp_path):
    with pytest.raises(SchemaError, match="names no node"):
        _letter(GR6_BODY + """\
terminals:
  elbow: {finish: {plane: on(x_height)}}
""", tmp_path)


def test_a_stop_on_a_free_end_is_refused(tmp_path):
    """A free end is already a Terminal; `stop:` names the other case."""
    with pytest.raises(SchemaError, match="is a FREE end"):
        _letter(GR6_BODY + """\
terminals:
  arm.end: {stop: true}
""", tmp_path)


def test_a_finish_on_a_junction_member_needs_a_stop(tmp_path):
    with pytest.raises(SchemaError, match="junction member"):
        _letter(GR6_BODY + """\
terminals:
  stem.top: {finish: {plane: on(x_height)}}
""", tmp_path)


def test_a_plane_is_checked_against_the_nodes_own_placement(tmp_path):
    """The whole argument for `on(<line>)` over `horizontal`: it is checkable."""
    with pytest.raises(SchemaError, match="claims this end lies on"):
        _letter(GR6_BODY + """\
terminals:
  arm.end: {finish: {plane: on(baseline)}}
""", tmp_path)


def test_stop_false_is_not_a_spelling(tmp_path):
    with pytest.raises(SchemaError, match="the word `true`"):
        _letter(GR6_BODY + """\
terminals:
  stem.top: {stop: false}
""", tmp_path)


def test_an_empty_entry_states_nothing_and_is_refused(tmp_path):
    with pytest.raises(SchemaError, match="states nothing"):
        _letter(GR6_BODY + """\
terminals:
  arm.end: {}
""", tmp_path)


def test_an_unknown_key_in_an_entry_is_refused(tmp_path):
    with pytest.raises(SchemaError):
        _letter(GR6_BODY + """\
terminals:
  arm.end: {finish: {plane: auto}, style: rounded}
""", tmp_path)


def test_a_derived_alternate_states_no_terminals(tmp_path):
    """A alternate states its own graph or derives one; the block is graph."""
    with pytest.raises(SchemaError, match="derives one"):
        _letter("""\
construction: {from: n/plain, transform: mirror-h, strength: is}
terminals:
  arm.end: {finish: {plane: auto}}
""", tmp_path)


def test_an_omitted_block_is_auto_everywhere(tmp_path):
    """The block is additive: a file that does not write it says what it said."""
    letter = _letter(GR6_BODY, tmp_path)
    assert letter.alternates["plain"].terminals == {}


def test_a_mirror_generates_its_images_entry(tmp_path):
    """`w`'s `ne` is the image of its `nw`, and so is its finish."""
    from phene_type.schema.loader import load_corpus

    letter = load_corpus().characters["w"]
    terminals = letter.alternates["plain"].terminals
    assert sorted(terminals) == ["ne", "nw"]
    assert terminals["ne"].finish == terminals["nw"].finish
    # and only ONE of them is authored: the census counts the source
    assert "nodes/ne" in letter.alternates["plain"].generated


def test_a_reframe_moves_the_line_the_plane_lies_on():
    """`W` is `w` reframed to cap, so `on(x_height)` becomes `on(cap_height)`."""
    from phene_type.schema.loader import load_corpus

    corpus = load_corpus()
    w = corpus.characters["w"].alternates["plain"].terminals
    W = corpus.characters["W"].alternates["plain"].terminals
    assert {n: s.finish.line for n, s in w.items()} == {"nw": "x_height",
                                                       "ne": "x_height"}
    assert {n: s.finish.line for n, s in W.items()} == {"nw": "cap_height",
                                                        "ne": "cap_height"}


def test_a_v_reflection_refuses_to_guess_a_planes_image(tmp_path):
    """cap_height's image under a turn is baseline, and the table says so once."""
    from phene_type.schema.expand import transform_alternate
    from phene_type.model.constructs import Construction

    letter = _letter("""\
nodes:
  stem.top:  {at: {h: left, v: top}}
  stem.foot: {at: {h: left, v: bottom}}
edges:
  stem: {role: stem, form: line, from: stem.top, to: stem.foot}
counters: {}
terminals:
  stem.foot: {finish: {plane: on(baseline)}}
""", tmp_path)
    construction = Construction(from_letter="b", from_alternate="plain",
                                transform="mirror-v", strength="is")
    with pytest.raises(SchemaError, match="reflects `v`"):
        transform_alternate(letter.alternates["plain"], construction,
                            where="t")


def test_a_genome_naming_a_plane_for_an_authored_role_is_reported():
    """The conflict column, exercised -- it reads zero on every shipped house."""
    import dataclasses

    from phene_type.schema.loader import load_corpus
    from phene_type.schema.validate_constructs import terminal_policy_conflicts

    corpus = load_corpus()
    genome = load_genome(genome_root() / "neutral-grotesque.yaml")
    assert terminal_policy_conflicts(corpus, genome) == ()
    house = dataclasses.replace(
        genome, terminal_roles={"arm": {"shear_reference": "perpendicular"}})
    found = terminal_policy_conflicts(corpus, house)
    assert found, "a genome naming a plane for `arm` contradicts 13 authored ends"
    assert {d.code for d in found} == {"terminal-policy-over-structure"}
    assert {d.severity for d in found} == {"warning"}
    assert all("the corpus wins" in d.message for d in found)


def test_describe_says_both_halves_of_the_block():
    """A construct the prose cannot see can be added anywhere without notice."""
    import sys
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(root / "tools"))
    import describe as describe_tool

    node = {"at": {"h": "right", "v": "top"}}
    plain = describe_tool.describe_node("ne", node, describe_tool.Marks(), "x")
    stated = describe_tool.describe_node(
        "ne", node, describe_tool.Marks(), "x",
        {"finish": {"plane": "on(x_height)"}})
    stopped = describe_tool.describe_node(
        "top", {"junction": "joint", "at": {"h": "left", "v": "top"}},
        describe_tool.Marks(), "B", {"stop": True})
    assert "cut ON the x height" in stated and stated.startswith(plain)
    assert "STATES" in stated
    assert "A stroke STOPS here" in stopped
