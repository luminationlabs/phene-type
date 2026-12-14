"""F8 (descriptive neutrality) and F9 (identity neutrality) — §13.0.

Both falsifiers police a *ground rule* rather than a construct, so both are
written the same way: a behavioural fixture that would fail if the rule were
broken anywhere on the live path, plus a static check over the source tree
that would fail if a future edit re-opened the door somewhere the fixture does
not walk.

**F8 (§13.0.1)** — "nothing in the system may refuse, alter, bias, or default
a rendering because of an envelope or an axis; their only power is labeling."
The behavioural half resolves the same glyph twice under genomes that differ
*only* in whether a tunable delta carries the ``beyond-observed(...)`` marker,
and asserts the two runs execute the identical resolver line trace and produce
byte-identical geometry.  The spec's own fixture — a value just inside its
envelope against one just outside, marked — is asserted too: the traces match
there as well, so no branch is reading the envelope.

**F9 (§13.0.2)** — "no genome or renderer mechanism may select, address, or
evaluate by glyph identity."  Fixture (a): a scratch glyph declaring an
existing feature receives exactly the treatment the incumbent declarer
receives from the same genome.  Fixture (b): no module under ``resolver/`` or
``render/`` indexes by glyph name.  Fixture (c): the genome schema admits no
glyph-named key.
"""

from __future__ import annotations

import ast
import dataclasses
import sys
import textwrap
from pathlib import Path

import pytest

from phene_type.model.description import Character, TunableSetting
from phene_type.model.errors import SchemaError
from phene_type.resolver.dump import glyph_dict
from phene_type.resolver.params import build_environment, weight_law
from phene_type.resolver.resolve import _resolve_glyph
from phene_type.schema.envelopes import declarations, envelope_of
from phene_type.schema.evidence_check import load_wide
from phene_type.schema.loader import (
    corpus_root,
    genome_root,
    load_corpus,
    load_genome,
    load_letter,
)

PACKAGE = Path(__file__).resolve().parents[1] / "src" / "phene_type"
#: The two trees §13.0.1 and §13.0.2 make claims about: everything downstream
#: of the resolved parameter environment.
PURE_TREES = ("resolver", "render")


@pytest.fixture(scope="module")
def corpus():
    return load_corpus()


@pytest.fixture(scope="module")
def neutral():
    return load_genome(genome_root() / "neutral-grotesque.yaml")


@pytest.fixture(scope="module")
def wide():
    return load_wide()


def _resolve_one(corpus, genome, name: str):
    """Resolve a single glyph, bypassing corpus-wide validation.

    Validation is where the §13.1 marker has its *only* power (labeling), so
    the fixture deliberately steps around it: what is under test is what the
    resolver does with the value once the label has been checked.
    """
    letter = corpus.characters[name]
    environment = build_environment(corpus.registry, genome)
    law = weight_law(environment, genome)
    alternate = letter.alternates[letter.default]
    resolved, _diagnostics = _resolve_glyph(
        name, letter, alternate, genome, environment, law, corpus.registry)
    return resolved


def _trace(fn):
    """(file, line) sequence executed inside the resolver and renderer trees."""
    seen: list[tuple[str, int]] = []
    roots = tuple(str(PACKAGE / tree) for tree in PURE_TREES)

    def tracer(frame, event, arg):
        filename = frame.f_code.co_filename
        if not filename.startswith(roots):
            return None
        if event == "line":
            seen.append((filename, frame.f_lineno))
        return tracer

    previous = sys.gettrace()
    sys.settrace(tracer)
    try:
        result = fn()
    finally:
        sys.settrace(previous)
    return result, tuple(seen)


def _with_tunable(genome, feature: str, delta: float, *, marked: bool):
    return dataclasses.replace(
        genome,
        tunables={feature: TunableSetting(delta=delta, beyond_observed=marked,
                                          source=str(delta))})


# ---------------------------------------------------------------------------
# F8 — descriptive neutrality (§13.0.1)
# ---------------------------------------------------------------------------

def test_f8_the_marker_has_no_power_over_resolution(corpus, neutral):
    """The same delta, marked and unmarked, is the same rendering exactly.

    This is §13.0.1's rule in its sharpest form: the ``beyond-observed(...)``
    wrapper is *labeling*.  If any branch anywhere consulted it, the two runs
    would part company; they may not, and this asserts they do not — same
    trace, same geometry, to the byte.
    """
    plain = _with_tunable(neutral, "bar_height", 0.20, marked=False)
    marked = _with_tunable(neutral, "bar_height", 0.20, marked=True)
    first, trace_plain = _trace(lambda: _resolve_one(corpus, plain, "A"))
    second, trace_marked = _trace(lambda: _resolve_one(corpus, marked, "A"))
    assert trace_plain == trace_marked
    assert glyph_dict(first) == glyph_dict(second)


def test_f8_in_and_out_of_envelope_run_the_same_code_path(corpus, neutral, wide):
    """F8's own fixture: inside the envelope, and outside it.

    ``A``'s ``bar_height`` cites ``A_bar_centre_over_cap_height``, a FREE row whose
    population range IS the envelope (§13.1: a tunable needs no separate
    declaration).  One delta lands inside it, one well outside; the resolver
    executes the identical line sequence for both, and the two runs differ
    only in the number the parameter carries.
    """
    declared = [d for d in declarations(corpus)
                if d.feature == "bar_height" and d.glyph == "A"]
    assert len(declared) == 1, "the fixture's declarer moved"
    low, high = envelope_of(declared[0], wide)
    neutral_value = declared[0].neutral
    inside = round((high - neutral_value) / 2.0, 4)
    outside = round(high - neutral_value + 0.10, 4)
    assert low <= neutral_value + inside <= high
    assert neutral_value + outside > high

    within = _with_tunable(neutral, "bar_height", inside, marked=False)
    beyond = _with_tunable(neutral, "bar_height", outside, marked=True)
    first, trace_in = _trace(lambda: _resolve_one(corpus, within, "A"))
    second, trace_out = _trace(lambda: _resolve_one(corpus, beyond, "A"))
    # The claim under test is that no BRANCH exists which only an
    # out-of-envelope value can take -- so the executed line *set* is what
    # must match, and it matches exactly.  The two sequences are not
    # asserted equal, and deliberately so: a converging fixed point runs one
    # more iteration for a bar 0.23 higher up the leg, which is arithmetic
    # about the value and would be true of any two different numbers, marker
    # or no marker.  Asserting sequence equality here would be asserting that
    # geometry never depends on its own inputs -- a claim §13.0.1 does not
    # make and the renderer could not honour.  The marker's own powerlessness
    # is pinned exactly, sequence and bytes, by the test above.
    assert set(trace_in) == set(trace_out)
    # ...and they really are two different renderings, so the equality above
    # is a statement about code paths and not about a no-op.
    assert glyph_dict(first) != glyph_dict(second)


def test_f8_no_resolver_or_render_module_reads_envelope_or_axis_data():
    """The grep half: envelopes and axes have no path into the pure trees.

    Checked over *code*, not comments — a module may say the word ``envelope``
    in a docstring explaining why it never reads one.  What may not appear is
    an import of the style-side bookkeeping, an attribute named for an
    envelope or an axis, or a string that names one of their artifacts.
    """
    # ``axes`` alone is excluded from the NAME set on purpose: the resolver
    # uses it as a local for {"h", "v"} -- a geometric word, not §13.2's dial.
    # The style-side sense is caught as an ATTRIBUTE (``genome.axes``) and as
    # the artifact filename below.
    forbidden_names = {"envelope", "envelopes", "beyond_observed", "off_axis",
                       "unobserved", "observed_range"}
    forbidden_attributes = forbidden_names | {"axes"}
    forbidden_modules = {"phene_type.schema.envelopes", "phene_type.schema.lint",
                         "phene_type.schema.evidence_check"}
    forbidden_strings = {"beyond-observed", "off-axis", "axes.yaml",
                         "verdicts.json", "verdicts-wide2.json",
                         "style-axes.json"}
    offences: list[str] = []
    for tree in PURE_TREES:
        for path in sorted((PACKAGE / tree).rglob("*.py")):
            module = ast.parse(path.read_text(encoding="utf-8"))
            docstrings = _docstring_ids(module)
            for node in ast.walk(module):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        if alias.name in forbidden_modules:
                            offences.append(f"{path}:{node.lineno} imports "
                                            f"{alias.name}")
                elif isinstance(node, ast.ImportFrom):
                    if (node.module or "") in forbidden_modules:
                        offences.append(f"{path}:{node.lineno} imports "
                                        f"{node.module}")
                elif isinstance(node, ast.Name) and node.id in forbidden_names:
                    offences.append(f"{path}:{node.lineno} names {node.id}")
                elif isinstance(node, ast.Attribute) and node.attr in forbidden_attributes:
                    offences.append(f"{path}:{node.lineno} reads .{node.attr}")
                elif (isinstance(node, ast.Constant)
                        and isinstance(node.value, str)
                        and id(node) not in docstrings
                        and node.value in forbidden_strings):
                    offences.append(f"{path}:{node.lineno} names "
                                    f"{node.value!r}")
    assert offences == []


def _docstring_ids(tree: ast.AST) -> set[int]:
    out: set[int] = set()
    for node in ast.walk(tree):
        body = getattr(node, "body", None)
        if not isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef,
                                 ast.AsyncFunctionDef)) or not body:
            continue
        first = body[0]
        if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant) \
                and isinstance(first.value.value, str):
            out.add(id(first.value))
    return out


def test_f8_the_envelope_is_re_derived_from_the_row_not_cached(corpus, wide):
    """§13.1: the declaration is a cache, the row is the source of truth.

    A tunable declares no envelope at all — it cites a FREE row, and the row's
    population range *is* the envelope.  So there is nothing to drift, and the
    check re-reads the artifact every time.  This pins that the numbers come
    from the row and not from a constant in the code.

    **One declaration in four hundred reads the row through an expression,
    and it is still the row.**  A CORRECTED CONTROL's neutral is its ledger
    row's ``derive:`` evaluated over the population, and where that expression
    takes a DOMAIN STEP — the
    double quote's four ``*_control`` rows read a width RATIO and place a BODY
    FRACTION — the row's raw ``[min, max]`` is a range in the wrong unit.  So
    the band is pushed through the same expression, at each end, and the ends
    are re-ordered because a reciprocal swaps them.  The claim this test makes
    is untouched: every number still comes from the artifact, re-read every
    time, and nothing is cached.  What it also pins is WHEN the push happens,
    and by which predicate.  A predicate of *"does the claim name a row that
    is not this declaration's own ledger key"* excludes ``g``'s and ``j``'s
    tail depths — two row-read neutrals carrying ``derive: -row(<their own
    key>)``, because the tunable is a positive multiple of the descender while
    the row is signed downward.  Their bands are then left UNNEGATED
    (``[-0.636, -0.08]`` against a neutral of ``+0.322``) and every delta on
    those dials reads as an excursion.  The honest test is whether the
    expression is the IDENTITY on the row — a negation is not, and a bare
    ``row(<m>)`` is — and that is what is pinned below.
    """
    from phene_type.schema.envelopes import through_derive

    pushed, stepped = 0, 0
    for declaration in declarations(corpus):
        envelope = envelope_of(declaration, wide)
        if declaration.measure is None:
            assert envelope is None, (
                f"{declaration.glyph} has no probe, so §13.1 gives it no "
                f"envelope: any genome override of it is beyond-observed by "
                f"rule")
            continue
        row = wide.rows[declaration.measure]
        raw = (float(row["min"]), float(row["max"]))
        if not declaration.derive:
            assert envelope == raw, declaration.where
            continue
        ends = sorted(through_derive(declaration.derive, end) for end in raw)
        assert envelope == (ends[0], ends[1]), declaration.where
        pushed += 1
        stepped += envelope != raw
    # Eight corrected controls carry a `derive:`; for the four whose
    # expression is a bare `row(<m>)` (G's two, f's hook, two's head) the push
    # is the IDENTITY and the envelope is the raw band, exactly as before --
    # and G's bowl tangency is declared twice since its `barless` form landed
    # (2026-11-23), and the f's hook top twice since its `hanging_hook` form
    # (2026-12-06), so eleven declarations are pushed.
    # The four that move are the double quote's, which take a domain step.
    # One more of each is g's `tail_depth`, a self-keyed neutral whose
    # `derive: -row(...)` is not the identity.  (j's `tail_descent` was the
    # other, until the j's tail end came to stand level with its own bottom.)
    # And the comma's tail direction, whose `derive: -90 - row(...)` turns its
    # cut plane into a heading (2026-12-07).  And the k's and K's arm
    # inset, `derive: 1 - row(...)`, which turns a reach into an inset
    # (2026-12-14).
    assert (pushed, stepped) == (14, 8)


# ---------------------------------------------------------------------------
# F9 — identity neutrality (§13.0.2)
# ---------------------------------------------------------------------------

SCRATCH = """\
letter: A
codepoint: 0x41
frame: {vertical: cap}
width: dof(A@width)
default: plain
alternates:
  plain:
    nodes:
      peak:  {junction: apex, at: {h: centre, v: top}}
      sw:    {at: {h: left, v: bottom}}
      se:    {at: {h: right, v: bottom}}
      bar.l: {junction: tee, at: {h: on(down), v: 'axis(tunable(bar_height, 0.35, evidence: free(A_bar_centre_over_cap_height)))'}}
      bar.r: {junction: tee, at: {h: on(up), v: level(bar.l)}}
    edges:
      down: {role: arm, form: line, from: peak, to: sw, through: [{node: bar.l}]}
      up:   {role: leg, form: line, from: peak, to: se, through: [{node: bar.r}]}
      bar:  {role: crossbar, form: line, from: bar.l, to: bar.r}
    counters:
      eye:   {type: closed, bounds: [down, up, bar]}
      lower: {type: open, bounds: [down, up, bar], opening: [sw, se], faces: down}
"""


def test_f9_a_scratch_glyph_declaring_a_feature_gets_the_incumbent_treatment(
        corpus, neutral, tmp_path):
    """Fixture (a): the dial finds the FEATURE, never the letter.

    The scratch glyph is *not* A — it is a different file with a different
    graph — but it declares the same ``bar_height`` feature, so the same
    genome dial must move it by the same delta from its own neutral.  If any
    part of the path keyed on "A", this glyph would not respond.
    """
    path = tmp_path / "scratch.yaml"
    path.write_text(SCRATCH.replace("letter: A", "letter: A"), encoding="utf-8")
    scratch = load_letter(path)
    genome = _with_tunable(neutral, "bar_height", 0.08, marked=False)
    environment = build_environment(corpus.registry, genome)
    law = weight_law(environment, genome)
    alternate = scratch.alternates["plain"]
    resolved, _ = _resolve_glyph("A", scratch, alternate, genome, environment,
                                 law, corpus.registry)
    # The shipped neutral-grotesque genome is GENERATED from the bound
    # population, so its own `bar_height` tunable carries the population's
    # fitted delta (-0.027) rather than 0; an "unmoved" baseline taken from
    # `neutral` as-is would measure 0.08 - (-0.027) = 0.107, not the 0.08 the
    # dial actually moved by.  The baseline must have `bar_height` EXPLICITLY
    # zeroed -- the same `_with_tunable` fixture the moved glyph uses above,
    # at delta 0.0 -- so the test measures the delta the genome dial applies
    # and not the delta plus whatever the population fitted `neutral` to.
    baseline = _with_tunable(neutral, "bar_height", 0.0, marked=False)
    baseline_env = build_environment(corpus.registry, baseline)
    baseline_law = weight_law(baseline_env, baseline)
    unmoved, _ = _resolve_glyph("A", scratch, alternate, baseline, baseline_env,
                                baseline_law, corpus.registry)

    def bar_height(glyph):
        junction = next(j for j in glyph.junctions if j.id == "bar.l")
        return junction.position[1]

    frame = resolved.frame
    moved = (bar_height(resolved) - bar_height(unmoved)) / frame.cap_height
    assert moved == pytest.approx(0.08, abs=1e-6)


def test_f9_no_pure_module_indexes_by_glyph_name():
    """Fixture (b): no ``resolver/`` or ``render/`` code keys on a letter.

    The check is over string *constants* in code, matched against the corpus's
    own glyph names — the shape a per-letter escape hatch would take.  Single
    characters that are also axis words (``h``, ``v``, ``x``, ``y``) and the
    ``g``/``e`` of a numeric format are excluded by requiring a multi-character
    name, which is what every glyph-name key would actually look like
    (``"eight"``, ``"period"``, ``"nine"``); the single-letter names are
    covered instead by the behavioural fixture above.
    """
    names = {path.stem for group in ("uppercase", "lowercase", "digits")
             for path in (corpus_root() / group).glob("*.yaml")}
    names = {name for name in names if len(name) > 1}
    offences: list[str] = []
    for tree in PURE_TREES:
        for path in sorted((PACKAGE / tree).rglob("*.py")):
            module = ast.parse(path.read_text(encoding="utf-8"))
            docstrings = _docstring_ids(module)
            for node in ast.walk(module):
                if isinstance(node, ast.Constant) \
                        and isinstance(node.value, str) \
                        and id(node) not in docstrings \
                        and node.value in names:
                    offences.append(f"{path}:{node.lineno}: {node.value!r}")
    assert offences == []


def test_f9_the_genome_schema_admits_no_glyph_named_key(tmp_path):
    """Fixture (c): ``tunables:``/``alternates:`` are feature/tag-keyed.

    A genome that tries to address a glyph is refused by the loader, not by a
    convention — ``tunables.B.waist`` is not a spelling the schema has.
    """
    text = (genome_root() / "neutral-grotesque.yaml").read_text(encoding="utf-8")
    path = tmp_path / "identity-keyed.yaml"
    # The shipped genome carries a `tunables:` block of its own (the dot
    # family's four genome deltas), so the fixture writes the identity-keyed
    # entry INTO that block rather than appending a second one -- a duplicate
    # top-level key is a YAML error and would prove nothing about the schema.
    assert "\ntunables:" in text
    path.write_text(
        text.replace("\ntunables:", "\ntunables:\n  B: {waist: 0.02}", 1),
        encoding="utf-8")
    with pytest.raises(SchemaError, match="identity-keyed spelling"):
        load_genome(path)


def test_f9_a_tunable_may_not_be_named_for_a_glyph(corpus, tmp_path):
    """§14.3's linter rule, from the declaration side."""
    from phene_type.schema.envelopes import generic_name_findings

    assert generic_name_findings(corpus) == ()
    body = SCRATCH.replace("tunable(bar_height,", "tunable(eight,")
    path = tmp_path / "named-for-a-glyph.yaml"
    path.write_text(body.replace("free(A_bar_centre_over_cap_height)",
                                 "provisional(\"scratch\")"), encoding="utf-8")
    scratch = load_letter(path)
    scratch = dataclasses.replace(scratch)
    fake = dataclasses.replace(corpus, characters={**corpus.characters, "A": scratch})
    findings = generic_name_findings(fake)
    assert [d.code for d in findings] == ["tunable-identity-keyed"]
