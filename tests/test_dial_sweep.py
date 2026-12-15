"""Every setting the playground offers draws every letter and figure.

The page (``site/py/playground.py``) offers each shipped style under its own
renderer with three main knobs -- the weight (a multiplier on both stem
weights, :data:`playground.WEIGHT_RANGE`), ``widths.scale`` and the
x-height -- and the style's shared axes where it states one.  The rule held
here: **every setting the page offers builds**, and the drawing keeps the
structure the descriptions promise.  A setting the engine cannot draw is a
range the page must not offer; it is not a refusal to accept.

Per glyph, at each setting:

* it **builds**: resolve, render and outline hygiene raise nothing (hygiene
  already holds the counters drawn to the counters declared);
* **an end the description stands on a metric line is cut on that line**:
  a terminal whose plane is authored ``on(<line>)`` resolves to the
  horizontal plane, whatever angle its stroke leaves the line at;
* **a point the description stands on a metric line keeps its ink on that
  line**: where a ``vertex`` or ``apex`` junction's node is placed at the
  ink's ``bottom`` or ``top`` (the v's, w's, V's and W's vertices, the
  w's, A's and W's apexes), no ink within two stems of the node passes that
  line;
* under the serif renderer, **a slab at an end standing on a horizontal
  metric line lies along that line** (read from the renderer's own sites,
  :func:`phene_type.render.serif.slab_sites`), and an end that takes a slab
  at the style's own settings still takes one.

The grid, for every shipped style under the renderer its genome names, at
its own seed, on the 62 letters and figures:

* the fast suite: each main knob alone at both ends of its slider
  (:func:`_fast_settings`) -- 38 builds, about 2.5 CPU-minutes, about 15
  seconds of the suite's wall time at ``-n auto``;
* the release suite: each main knob alone at the four interior points of
  six evenly spaced across its slider, and the eight corners of weight,
  width and x-height together (:func:`_release_settings`) -- 117 builds,
  about 8 CPU-minutes.

The inside corner radius, which moves every inside corner of a letter at
once, is swept as a main knob is, with no diagnostic the style's own build
does not carry: at its slider's top in the fast suite, at two points inside
in the release suite.

The per-style dials below the main knobs are held at their slider ends by
the rule check in the fast suite and by a sampled build in the release suite
(see the section "the per-style dials at their slider ends").

A failure names the style, the setting, the glyph and the error.
"""

from __future__ import annotations

import importlib.util
import itertools
from functools import lru_cache
from pathlib import Path

import pytest

from phene_type import api
from phene_type.model.errors import ValidationError

SITE_PY = Path(__file__).resolve().parents[1] / "site" / "py"


def _load_playground():
    spec = importlib.util.spec_from_file_location(
        "sweep_playground", SITE_PY / "playground.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


playground = _load_playground()

#: Six points evenly spaced across a slider, its two ends included.
SPACING = (0.0, 0.2, 0.4, 0.6, 0.8, 1.0)
#: An end is on a metric line within this many font units (the serif
#: renderer's own ``_ON_LINE``).
ON_LINE = 2.0


@lru_cache(maxsize=1)
def corpus():
    return api.load_corpus()


@lru_cache(maxsize=1)
def glyph_names() -> tuple[str, ...]:
    """Every letter and figure the corpus describes."""
    return tuple(sorted(
        name for name, character in corpus().characters.items()
        if character.codepoint is not None
        and chr(character.codepoint).isascii()
        and chr(character.codepoint).isalnum()))


@lru_cache(maxsize=None)
def knobs(style: str) -> tuple[dict, ...]:
    """The style's main knobs as the page offers them."""
    return tuple(playground.describe(style)["knobs"])


def _point(knob: dict, share: float) -> float:
    value = knob["min"] + share * (knob["max"] - knob["min"])
    return playground._on_grid(value, knob["min"], knob["max"], knob["step"])


def _singles(style: str, shares) -> list[tuple[str, dict]]:
    out = []
    for knob in knobs(style):
        for share in shares:
            value = _point(knob, share)
            if abs(value - knob["value"]) < knob["step"] / 2:
                continue                    # the style's own setting
            out.append((style, {knob["path"]: value}))
    return out


def _fast_settings() -> list[tuple[str, dict]]:
    """Each main knob alone at both ends of its slider, every style."""
    return [setting for style in playground.styles()
            for setting in _singles(style, (0.0, 1.0))]


#: The knobs whose corners are swept together.
CORNER_KNOBS = (playground.WEIGHT, "widths.scale", "metrics.x_height")


def _release_settings() -> list[tuple[str, dict]]:
    """Each main knob alone at the interior points of :data:`SPACING`, and
    the corners of :data:`CORNER_KNOBS` together, every style."""
    out = []
    for style in playground.styles():
        out += _singles(style, SPACING[1:-1])
        ends = [[(k["path"], k["min"]), (k["path"], k["max"])]
                for k in knobs(style) if k["path"] in CORNER_KNOBS]
        for corner in itertools.product(*ends):
            out.append((style, dict(corner)))
    return out


def _id(setting) -> str:
    style, params = setting
    return style + ":" + ",".join(f"{path.split('.')[-1]}={value:g}"
                                  for path, value in params.items())


# ---------------------------------------------------------------------------
# what is checked
# ---------------------------------------------------------------------------

@lru_cache(maxsize=1)
def authored_lines() -> dict[tuple[str, str], str]:
    """``{(glyph, terminal): line}`` for every end whose plane the
    description authors on a metric line (``finish: {plane: on(<line>)}``)."""
    out = {}
    for name, character in corpus().characters.items():
        for alternate in character.alternates.values():
            for node, spec in alternate.terminals.items():
                finish = getattr(spec, "finish", None)
                if finish is not None and finish.plane == "on":
                    out[(name, node)] = finish.line
    return out


def _lines(frame) -> dict[str, float]:
    return {"baseline": frame.baseline, "x_height": frame.x_height,
            "cap_height": frame.cap_height, "ascender": frame.ascender,
            "descender": frame.descender}


def _line_of(frame, y: float) -> str | None:
    for name, value in _lines(frame).items():
        if abs(y - value) <= ON_LINE:
            return name
    return None


def _ends_on_lines(glyph) -> dict[str, str]:
    """``{terminal id: line}`` for every end standing on a horizontal metric
    line: authored there, or cut on the horizontal plane through a node on
    one."""
    out = {}
    for terminal in glyph.terminals:
        line = authored_lines().get((glyph.name, terminal.id))
        if line is None and terminal.shear_reference == "horizontal":
            line = _line_of(glyph.frame, terminal.position[1])
        if line is not None:
            out[terminal.id] = line
    return out


def _slabs(glyph, genome) -> dict[str, object]:
    """The serif renderer's slabs on a glyph, with the genome's own
    ``renderer_params.serif`` attached as the build attaches them."""
    from phene_type.build.driver import inject_renderer_params
    from phene_type.render import serif
    glyph = inject_renderer_params(glyph, genome, "serif")
    return {site.where: site for site in serif.slab_sites(glyph)}


@lru_cache(maxsize=None)
def _own_slabbed_ends(style: str) -> dict[str, frozenset[str]]:
    """Per glyph, the ends standing on a line that take a slab at the
    style's own settings."""
    genome = api.load_genome(style)
    resolved = api.resolve(corpus(), genome, seed=genome.seed,
                           glyphs=list(glyph_names()))
    out = {}
    for name, glyph in resolved.glyphs.items():
        slabs = _slabs(glyph, genome)
        out[name] = frozenset(end for end in _ends_on_lines(glyph)
                              if end in slabs)
    return out


#: The junction kinds that are a point: two strokes meeting at one node.
POINT_JUNCTIONS = ("vertex", "apex")


@lru_cache(maxsize=1)
def ink_pinned_points() -> dict[tuple[str, str], str]:
    """``{(glyph, node): "bottom" | "top"}`` for every point -- a
    ``vertex`` or ``apex`` junction -- the description places at the ink's
    bottom or top, in any alternate."""
    out = {}
    for name, character in corpus().characters.items():
        for alternate in character.alternates.values():
            for node_id, node in alternate.nodes.items():
                at = node.at_v
                if (node.junction in POINT_JUNCTIONS and at is not None
                        and at.domain == "ink" and at.number in (0.0, 1.0)):
                    out[(name, node_id)] = "bottom" if at.number == 0.0 \
                        else "top"
    return out


#: The line a character's ink tops out on, by its declared vertical frame.
TOP_LINE = {"x": "x_height", "cap": "cap_height", "ascender": "ascender"}


def _points_off_their_line(glyph, outlines) -> list[str]:
    """A point stood at the ink's bottom (the baseline) or top (the line
    its character's vertical frame tops out on) whose ink, within two stems
    of its node, passes that line."""
    out = []
    reach = 2.0 * float(glyph.style.stem_width)
    lines = _lines(glyph.frame)
    vertical = corpus().characters[glyph.name].vertical
    for junction in glyph.junctions:
        side = ink_pinned_points().get((glyph.name, junction.id))
        if side is None:
            continue
        x, _y = junction.position
        near = [p[1] for contour in outlines for segment in contour
                for p in segment if abs(p[0] - x) <= reach]
        if not near:
            continue
        if side == "bottom":
            line = lines["baseline"]
            past = line - min(near)
        else:
            top = TOP_LINE.get(vertical)
            if top is None:
                continue
            line = lines[top]
            past = max(near) - line
        if past > ON_LINE:
            out.append(f"{junction.id} stands on the line at y {line:.0f} "
                       f"but its ink passes it by {past:.0f} units")
    return out


def _structure(style: str, genome, glyph, outlines=None) -> list[str]:
    """What a drawn glyph breaks of the structure checks above."""
    out = []
    frame = glyph.frame
    if outlines is not None:
        out += _points_off_their_line(glyph, outlines)
    for terminal in glyph.terminals:
        line = authored_lines().get((glyph.name, terminal.id))
        if line is not None and terminal.shear_reference != "horizontal":
            out.append(f"{terminal.id} stands on the {line} line but is cut "
                       f"on the {terminal.shear_reference} plane")
    if genome.renderer != "serif":
        return out
    slabs = _slabs(glyph, genome)
    for end, line in sorted(_ends_on_lines(glyph).items()):
        site = slabs.get(end)
        if site is None:
            if end in _own_slabbed_ends(style).get(glyph.name, ()):
                out.append(f"{end} stands on the {line} line and takes a "
                           f"slab at the style's own settings, none here")
            continue
        level = abs(site.across[0]) > 0.999
        on = abs(site.node[1] - _lines(frame)[line]) <= ON_LINE
        if not (level and on):
            out.append(f"{end} stands on the {line} line but its slab lies "
                       f"along ({site.across[0]:.2f}, {site.across[1]:.2f}) "
                       f"at y {site.node[1]:.0f}")
    return out


def _first_line(error: Exception) -> str:
    return f"{type(error).__name__}: {str(error).strip().splitlines()[0][:160]}"


def failures(style: str, params: dict) -> list[str]:
    """Every failure at one setting, one line each: ``glyph: what``.

    The setting goes through the page's own mapping (``playground._genome``),
    so the weight knob is the page's.  One build of every glyph with the
    full rule check, as the page's first draw runs it; where that raises, the
    rule check's refusal is the setting's one failure, and any other error
    is pinned to its glyphs by building each alone."""
    genome = playground._genome(style, playground._key(params))
    renderer = genome.renderer
    names = list(glyph_names())
    out: list[str] = []
    try:
        result = api.build(corpus(), genome, renderer=renderer,
                           seed=genome.seed, epoch=0, glyphs=names)
        drawn = dict(result.resolved)
        inks = dict(result.outlines)
    except ValidationError as error:
        return [f"(rule check): {_first_line(error)}"]
    except Exception:               # pinned to its glyphs below
        drawn = {}
        inks = {}
        for name in names:
            try:
                result = api.build(corpus(), genome, renderer=renderer,
                                   seed=genome.seed, epoch=0, glyphs=[name],
                                   validate="none")
            except Exception as error:
                out.append(f"{name}: {_first_line(error)}")
                continue
            drawn[name] = result.resolved[name]
            inks[name] = result.outlines[name]
    for name in sorted(drawn):
        out += [f"{name}: {problem}"
                for problem in _structure(style, genome, drawn[name],
                                          inks.get(name))]
    return out


def _report(setting, found: list[str]) -> str:
    style, params = setting
    genome = api.load_genome(style)
    head = (f"{style} (renderer {genome.renderer}, seed {genome.seed}) at "
            + ", ".join(f"{path} {value:g}" for path, value in params.items()))
    return head + ":\n  " + "\n  ".join(found)


# ---------------------------------------------------------------------------
# the tests
# ---------------------------------------------------------------------------

#: Settings that fail today: ``{(style, ((path, value), ...)): reason}``,
#: the params sorted by path, each reason tied to the work that owns it; a
#: fix removes its entries.  Empty since 2026-12-09: the s at weight 1.4 with
#: the shortest x-height and the slab's a there drew a swallowtail's loop as a
#: hole until a folded rail was cut back to its envelope
#: (``grotesque._without_swallowtails``).
KNOWN: dict[tuple[str, tuple], str] = {}


def _mark(setting):
    style, params = setting
    reason = KNOWN.get((style, tuple(sorted(params.items()))))
    if reason is None:
        return pytest.param(setting, id=_id(setting))
    return pytest.param(setting, id=_id(setting),
                        marks=pytest.mark.xfail(reason=reason, strict=True))


@pytest.mark.parametrize("setting", [_mark(s) for s in _fast_settings()])
def test_each_main_knob_at_either_end_draws_every_letter_and_figure(setting):
    found = failures(*setting)
    assert found == [], _report(setting, found)


@pytest.mark.release
@pytest.mark.parametrize("setting", [_mark(s) for s in _release_settings()])
def test_the_main_knobs_across_and_at_their_corners_draw_every_letter(setting):
    found = failures(*setting)
    assert found == [], _report(setting, found)


# ---------------------------------------------------------------------------
# the per-style dials at their slider ends
# ---------------------------------------------------------------------------
#
# Every other dial the page offers (the groups below the main knobs: the
# weights, metrics, widths, roles, counters, spacing, kerning and tunables)
# runs only where its style can draw it moved alone (``playground._limits``).
# Held here, for every shipped style, each dial alone at each end of its
# slider, from the style's own settings:
#
# * fast: the rule check (``api.validate``, the full rule set the page's
#   first draw runs) passes every end; the spacing solver's condition holds
#   at every spacing end; every arch resolves at every end of the arch's two
#   heights; and one step past an end a limit set, the check the limit was
#   read from refuses.  About 3,000 rule checks, 3.6 CPU-minutes and 45
#   seconds of the suite's wall time at ``-n auto`` (the corpus-only lint, a
#   pure function of the corpus, is run once per process: :func:`lint_once`).
# * release: the 62 letters and figures build, with the structure checks
#   above, at every end of every spacing dial and of the arch's two heights,
#   and at a seeded sample of the other ends (:data:`SAMPLED_ENDS` a style):
#   204 builds, about 2 minutes of wall time at ``-n auto``.
#
# Not held: a build at every end (about 2 CPU-hours), and any two dials moved
# together, which the page refuses in plain words when drawn.

#: How many ends a style, besides its spacing and arch dials, the release
#: half builds.
SAMPLED_ENDS = 6
#: The arch's two heights, which only an arch reads.
ARCH_DIALS = ("roles.shoulder.descent", "roles.shoulder.spring")


def _dial_ends(style: str) -> list[tuple[str, float]]:
    """``(path, value)`` for each per-style dial at each end of its slider
    that is not the style's own value."""
    out = []
    for group in playground.describe(style)["groups"]:
        for dial in group["dials"]:
            for end in (dial["min"], dial["max"]):
                if abs(end - dial["value"]) >= dial["step"] / 2:
                    out.append((dial["path"], end))
    return out


@pytest.fixture
def lint_once(monkeypatch):
    """The rule check's corpus lint, run once per corpus: it reads the corpus
    and its files and nothing of the genome, so every rule check after the
    first returns the same findings the first did."""
    from phene_type.schema import lint
    real, seen = lint.lint, {}

    def once(corpus, **options):
        key = (id(corpus), tuple(sorted(options.items())))
        if key not in seen:
            seen[key] = real(corpus, **options)
        return seen[key]

    monkeypatch.setattr(lint, "lint", once)


def _unsolvable(genome) -> list[str]:
    """The sides the spacing solver cannot solve on ``genome``: the build's
    own check, which reads the spanning multiplier under the solver's
    condition (:func:`phene_type.spacing.sidebearings.check_solvable`)."""
    from phene_type.spacing import sidebearings
    policy = sidebearings.SpacingPolicy.from_genome(genome)
    return list(sidebearings.check_solvable(policy))


def _unresolved(genome) -> list[str]:
    out = []
    for name in playground._arch_glyphs():
        try:
            api.resolve(corpus(), genome, seed=genome.seed, validate="none",
                        glyphs=[name])
        except Exception as error:
            out.append(f"{name}: {_first_line(error)}")
    return out


def _refusals(path: str, genome) -> list[str]:
    """What refuses ``genome`` at a per-style dial's setting: the rule
    check, and for a spacing dial or an arch height what draws it."""
    out = [f"(rule check): {d.code}" for d in api.validate(corpus(), genome)
           if d.severity == "error"]
    if path.startswith("spacing."):
        out += [f"(spacing) {side}" for side in _unsolvable(genome)]
    if path in ARCH_DIALS:
        out += _unresolved(genome)
    return out


@pytest.mark.parametrize("style", playground.styles())
def test_every_per_style_dial_at_either_end_passes_the_rule_check(style,
                                                                   lint_once):
    found = []
    for path, value in _dial_ends(style):
        genome = playground._genome(style, playground._key({path: value}))
        found += [f"{path} {value:g}: {problem}"
                  for problem in _refusals(path, genome)]
    genome = api.load_genome(style)
    assert found == [], (f"{style} (renderer {genome.renderer}, seed "
                         f"{genome.seed}):\n  " + "\n  ".join(found))


def _refused_by_its_check(path: str, genome) -> list[str]:
    """What the check a limit was read from refuses of ``genome``: the
    tunables' envelope check for a tunable (the rule check's own, alone),
    the spacing solver's condition for a spacing dial, the arch
    construction for an arch height."""
    if path.startswith("tunables."):
        from phene_type.schema.envelopes import check_tunables
        from phene_type.schema.evidence_check import load_wide
        return [d.code for d in check_tunables(corpus(), genome, load_wide())
                if d.severity == "error"]
    if path.startswith("spacing."):
        return _unsolvable(genome)
    if path == "metrics.ascender":
        return _heads_lost(genome)
    if path == playground.OPENNESS:
        return _balls_closed(genome)
    return _unresolved(genome)


def _stroke_unresolved(path: str, genome) -> list[str]:
    """The glyphs whose descriptions place a node by the tunable ``path``
    names that ``genome`` cannot resolve: what a stroke's own limit reads
    (``playground._through_limits``)."""
    feature = path.split(".", 1)[1]
    names = sorted(
        name for name, character in corpus().characters.items()
        for alternate in character.alternates.values()
        for node in alternate.nodes.values()
        if node.at_v is not None and node.at_v.kind == "tunable"
        and getattr(node.at_v.form, "name", None) == feature)
    out = []
    for name in dict.fromkeys(names):
        try:
            api.resolve(corpus(), genome, seed=genome.seed, validate="none",
                        glyphs=[name])
        except Exception as error:
            out.append(f"{name}: {_first_line(error)}")
    return out


def _balls_closed(genome) -> list[str]:
    """The glyphs whose aperture mouth ends in a ball at the style's own
    settings that ``genome`` cannot build: what the openness limit reads
    (``playground._ball_limits``)."""
    from phene_type.build.driver import inject_renderer_params
    from phene_type.render import serif
    own = api.load_genome(genome.name)
    names = [name for name, glyph in playground._own_resolved(genome.name).items()
             if serif.ball_clearance(
                 inject_renderer_params(glyph, own, "serif")) is not None]
    out = []
    for name in names:
        try:
            api.build(corpus(), genome, renderer=genome.renderer,
                      seed=genome.seed, epoch=0, glyphs=[name],
                      validate="none")
        except Exception as error:
            out.append(f"{name}: {_first_line(error)}")
    return out


def _span(contour) -> float:
    xs = [point[0] for segment in contour for point in segment]
    return max(xs) - min(xs)


def _heads_lost(genome) -> list[str]:
    """The head serifs on the ascender that the style draws at its own
    settings and ``genome`` draws shorter by more than a unit, or not at
    all: what the ascender's limit reads (``playground._head_limits``)."""
    names = list(glyph_names())
    resolved = api.resolve(corpus(), genome, seed=genome.seed,
                           validate="none", glyphs=names)
    own = api.load_genome(genome.name)
    own_resolved = api.resolve(corpus(), own, seed=own.seed, validate="none",
                               glyphs=names)
    out = []
    for name in names:
        before = _slabs(own_resolved.glyphs[name], own)
        after = _slabs(resolved.glyphs[name], genome)
        frame = own_resolved.glyphs[name].frame
        for where, site in before.items():
            if abs(site.node[1] - frame.ascender) > ON_LINE:
                continue
            now = after.get(where)
            if now is None or _span(now.contour) < _span(site.contour) - 1.0:
                out.append(f"{name}: {where}")
    return out


@pytest.mark.parametrize("style", playground.styles())
def test_one_step_past_an_end_a_limit_set_is_refused(style, lint_once):
    """A limit stops a slider where its check starts refusing, not short of
    it: a step past an end the style's limit set, the check the limit was
    read from refuses."""
    limits = playground._limits(style)
    through = playground._through_limits(style)
    checked = 0
    for group in playground.describe(style)["groups"]:
        for dial in group["dials"]:
            limit = limits.get(dial["path"])
            if limit is None:
                continue
            step = dial["step"]
            own = through.get(dial["path"])
            for bound, end, past, mine in (
                    (limit.low, dial["min"], -step, own.low if own else None),
                    (limit.high, dial["max"], step, own.high if own else None)):
                if bound is None or abs(end - bound) > step + 1e-9:
                    continue                # the slider's own end, not the limit's
                value = round(end + past, 10)
                genome = playground._genome(
                    style, playground._key({dial["path"]: value}))
                refused = (_stroke_unresolved(dial["path"], genome)
                           if mine is not None and bound == mine
                           else _refused_by_its_check(dial["path"], genome))
                assert refused, (
                    f"{style}: {dial['path']} {value:g}, one step past the "
                    f"end {end:g} its limit set, is not refused")
                checked += 1
    assert checked, style


def _far_quadrants(glyph) -> list[float]:
    """Per arch of ``glyph`` that ends on a free terminal, how far its blend
    (where the curve becomes the straight run) stands below its crown."""
    out = []
    edges: dict[str, list] = {}
    for segment in glyph.segments:
        if segment.form == "arch":
            edges.setdefault(segment.parent_edge, []).append(segment)
    for segments in edges.values():
        last = segments[-1]
        if not any(t.segment == last.id and t.which_end == "end"
                   for t in glyph.terminals):
            continue
        cubics = [cubic for s in segments for cubic in s.centerline]
        blend = cubics[-1][0]
        up = cubics[-1][-1][1] < cubics[0][0][1]
        ys = [p[1] for cubic in cubics for p in cubic]
        out.append(max(ys) - blend[1] if up else blend[1] - min(ys))
    return out


@pytest.mark.parametrize("style", [
    s for s in playground.styles()
    if "roles.shoulder.descent" in playground._limits(s)])
def test_the_descent_top_leaves_a_far_quadrant_that_can_be_drawn(style):
    """At the top of the descent's slider every arch's far quadrant stands
    at least :data:`phene_type.resolver.curves.ARCH_QUADRANT_FLOOR` below
    its crown (the construction refuses a shorter one, which the outline
    cannot draw as a curve), and the slider stops at the last step that
    does: a step above it, the arch construction refuses."""
    from phene_type.resolver.curves import ARCH_QUADRANT_FLOOR
    dial = next(d for group in playground.describe(style)["groups"]
                for d in group["dials"] if d["path"] == "roles.shoulder.descent")
    genome = playground._genome(
        style, playground._key({dial["path"]: dial["max"]}))
    resolved = api.resolve(corpus(), genome, seed=genome.seed,
                           validate="none", glyphs=list(playground._arch_glyphs()))
    heights = [h for glyph in resolved.glyphs.values()
               for h in _far_quadrants(glyph)]
    assert heights and min(heights) >= ARCH_QUADRANT_FLOOR, (style, heights)
    above = playground._genome(style, playground._key(
        {dial["path"]: round(dial["max"] + dial["step"], 10)}))
    assert _unresolved(above), style


def _release_ends() -> list[tuple[str, dict]]:
    """Every end of every spacing dial, arch height, the ascender and the
    openness, and a seeded sample of :data:`SAMPLED_ENDS` other ends, each
    style."""
    import random
    out = []
    for style in playground.styles():
        ends = _dial_ends(style)
        drawn = [end for end in ends
                 if end[0].startswith("spacing.") or end[0] in ARCH_DIALS
                 or end[0] in ("metrics.ascender", playground.OPENNESS)]
        rest = [end for end in ends if end not in drawn
                and end[0] != playground.corner_path(style)]   # its own test
        drawn += random.Random(f"{style} 7").sample(rest, SAMPLED_ENDS)
        out += [(style, {path: value}) for path, value in drawn]
    return out


@pytest.mark.release
@pytest.mark.parametrize("setting", [_mark(s) for s in _release_ends()])
def test_a_per_style_dial_at_an_end_draws_every_letter_and_figure(setting):
    found = failures(*setting)
    assert found == [], _report(setting, found)


def _through_ends() -> list[tuple[str, dict]]:
    """Each style's dials whose slider a stroke's own description ends
    (``playground._through_limits``, the binding limit on that side), at that
    end: read every time, never left to the seeded sample above."""
    out = []
    for style in playground.styles():
        limits = playground._limits(style)
        through = playground._through_limits(style)
        for group in playground.describe(style)["groups"]:
            for dial in group["dials"]:
                own, limit = through.get(dial["path"]), limits.get(dial["path"])
                if own is None or limit is None:
                    continue
                for mine, bound, end in ((own.low, limit.low, dial["min"]),
                                         (own.high, limit.high, dial["max"])):
                    if mine is not None and bound == mine:
                        out.append((style, {dial["path"]: end}))
    return out


def test_the_f_turn_is_limited_where_its_stem_meets_its_bar():
    """Decision 2026-12-14: the f's stem ends at its turn and passes through
    the bar's cross on the x-height, so the turn cannot stand below the bar
    (``on(stem) has no solution``).  The dial stops with the turn level with
    the bar: the neutral 1.164 less 1.0, a delta of -0.164 on every style,
    where the population's envelope reached -0.309."""
    for style in playground.styles():
        limit = playground._limits(style)["tunables.f@turn_height"]
        assert limit.low == pytest.approx(-0.164), style
        assert limit.why == playground.LIMIT_THROUGH, style


@pytest.mark.release
@pytest.mark.parametrize("setting", [_mark(s) for s in _through_ends()])
def test_a_dial_at_its_stroke_limit_draws_every_letter_and_figure(setting):
    found = failures(*setting)
    assert found == [], _report(setting, found)


# ---------------------------------------------------------------------------
# the inside corner radius across its slider
# ---------------------------------------------------------------------------
#
# The radius moves every inside corner of a letter at once (decision
# 2026-12-13: the class's measured value, 0, unless a genome states one), so
# it is swept as a main knob is: every letter and figure builds, keeps the
# structure checks above, and carries no diagnostic the style's own build
# does not.  Fast: the slider's top on every style.  Release: two points
# inside.


def _corner_settings(shares) -> list[tuple[str, dict]]:
    out = []
    for style in playground.styles():
        dial = playground._corner_dial(style)
        assert dial is not None, style
        for share in shares:
            value = _point(dial, share)
            if abs(value - dial["value"]) >= dial["step"] / 2:
                out.append((style, {dial["path"]: value}))
    return out


def _diagnostics(genome) -> set[tuple[str, str, str]]:
    result = api.build(corpus(), genome, renderer=genome.renderer,
                       seed=genome.seed, epoch=0, glyphs=list(glyph_names()))
    return {(d.severity, d.code, d.where) for d in result.diagnostics}


@lru_cache(maxsize=None)
def _own_diagnostics(style: str) -> frozenset:
    return frozenset(_diagnostics(api.load_genome(style)))


def _corner_failures(style: str, params: dict) -> list[str]:
    found = failures(style, params)
    if found:
        return found
    genome = playground._genome(style, playground._key(params))
    new = _diagnostics(genome) - _own_diagnostics(style)
    return [f"new diagnostic: [{severity}] {code} at {where}"
            for severity, code, where in sorted(new)]


@pytest.mark.parametrize("setting", [pytest.param(s, id=_id(s))
                                     for s in _corner_settings((1.0,))])
def test_the_inside_corner_radius_at_its_top_draws_every_letter_and_figure(
        setting):
    found = _corner_failures(*setting)
    assert found == [], _report(setting, found)


@pytest.mark.release
@pytest.mark.parametrize("setting", [pytest.param(s, id=_id(s))
                                     for s in _corner_settings((0.25, 0.5))])
def test_the_inside_corner_radius_across_its_slider_draws_every_letter(
        setting):
    found = _corner_failures(*setting)
    assert found == [], _report(setting, found)


def test_the_sweep_covers_every_style_and_main_knob():
    """The grid follows the page: every shipped style, each of its main
    knobs at both ends in the fast half and inside in the release half."""
    fast = _fast_settings()
    release = _release_settings()
    for style in playground.styles():
        for knob in knobs(style):
            ends = {params[knob["path"]] for s, params in fast
                    if s == style and list(params) == [knob["path"]]}
            assert {knob["min"], knob["max"]} - {knob["value"]} <= ends
            inside = [params for s, params in release
                      if s == style and list(params) == [knob["path"]]]
            assert len(inside) >= 3, (style, knob["path"])
    assert len(glyph_names()) == 62


def _runs(outline, y: float) -> list[tuple[float, float]]:
    """Where an outline's ink crosses the horizontal line ``y`` (even-odd,
    which the outline's own winding agrees with away from its holes)."""
    crossings = []
    for contour in outline:
        for p0, c1, c2, p3 in contour:
            previous = p0
            for step in range(1, 33):
                t = step / 32.0
                m = 1.0 - t
                point = tuple(m * m * m * p0[i] + 3 * m * m * t * c1[i]
                              + 3 * m * t * t * c2[i] + t * t * t * p3[i]
                              for i in (0, 1))
                (x0, y0), (x1, y1) = previous, point
                if (y0 <= y < y1) or (y1 <= y < y0):
                    crossings.append(x0 + (y - y0) * (x1 - x0) / (y1 - y0))
                previous = point
    crossings.sort()
    return list(zip(crossings[0::2], crossings[1::2]))


def _foot_wings(outline, top: float) -> tuple[float, float]:
    """A plumb stem's foot slab: how far its ink reaches past the stem's
    left and right flanks, in font units, read two units above the baseline
    against the stem a quarter of the way up to ``top`` (under an H's bar)."""
    stem = _runs(outline, 0.25 * top)[0]
    foot = _runs(outline, 2.0)[0]
    return stem[0] - foot[0], foot[1] - stem[1]


@pytest.mark.parametrize("style", [
    s for s in playground.styles()
    if api.load_genome(s).renderer == "serif"])
def test_a_slab_keeps_its_reach_as_the_weight_knob_moves(style):
    """The serif renderer's rule 10: a slab's reach is a length of the
    style at its own weight.  The l's and the H's foot wings read the same
    length in font units at the weight knob's two ends as at the style's
    own weight, while the stems they stand on change."""
    readings = {}
    for weight in (playground.WEIGHT_RANGE[0], 1.0, playground.WEIGHT_RANGE[1]):
        params = {} if weight == 1.0 else {playground.WEIGHT: weight}
        genome = playground._genome(style, playground._key(params))
        result = api.build(corpus(), genome, renderer=genome.renderer,
                           seed=genome.seed, epoch=0, glyphs=["l", "H"],
                           validate="none")
        readings[weight] = (
            _foot_wings(result.outlines["l"],
                        result.resolved["l"].frame.x_height),
            _foot_wings(result.outlines["H"],
                        result.resolved["H"].frame.cap_height))
    own = readings[1.0]
    for weight, wings in readings.items():
        for (left, right), (own_left, own_right) in zip(wings, own):
            assert abs(left - own_left) <= 1.0 \
                and abs(right - own_right) <= 1.0, (
                    f"{style} (renderer serif, seed {playground._base(style).seed}) "
                    f"at weight {weight:g}: foot wings {left:.1f}/{right:.1f} "
                    f"units against {own_left:.1f}/{own_right:.1f} at its own "
                    f"weight")


def _foot_plateau(outline, x_height: float) -> tuple[float, float]:
    """The l's stem, and how high its foot slab's tip face stands: the
    highest ink half a unit inside the right wing's tip, in font units."""
    stem = _runs(outline, 0.5 * x_height)[0]
    tip = _runs(outline, 2.0)[0][1] - 0.5
    y = 0.0
    while any(a <= tip <= b for a, b in _runs(outline, y + 0.25)):
        y += 0.25
    return stem[1] - stem[0], y


@pytest.mark.parametrize("style", [
    s for s in playground.styles()
    if api.load_genome(s).renderer == "serif"])
def test_a_slab_stands_as_deep_as_its_style_states_as_the_weight_knob_moves(
        style):
    """The serif renderer's rule 12: a slab's depth follows the stem drawn
    as the power the style states (``depth_exponent``).  The l's foot
    plateau, at the weight knob's two ends, stands its own-weight height
    times the stem's ratio to its own raised to that power, within a unit."""
    exponent = float(api.load_genome(style).renderer_params.get(
        "serif", {}).get("depth_exponent", 1.0))
    readings = {}
    for weight in (playground.WEIGHT_RANGE[0], 1.0, playground.WEIGHT_RANGE[1]):
        params = {} if weight == 1.0 else {playground.WEIGHT: weight}
        genome = playground._genome(style, playground._key(params))
        result = api.build(corpus(), genome, renderer=genome.renderer,
                           seed=genome.seed, epoch=0, glyphs=["l"],
                           validate="none")
        readings[weight] = _foot_plateau(result.outlines["l"],
                                         result.resolved["l"].frame.x_height)
    own_stem, own_plateau = readings[1.0]
    for weight, (stem, plateau) in readings.items():
        expected = own_plateau * (stem / own_stem) ** exponent
        assert abs(plateau - expected) <= 1.0, (
            f"{style} (renderer serif, seed {playground._base(style).seed}) "
            f"at weight {weight:g}: the l's foot plateau {plateau:.2f} units "
            f"on a {stem:.1f} stem, against {expected:.2f} for exponent "
            f"{exponent:g} ({own_plateau:.2f} on {own_stem:.1f} at its own "
            f"weight)")


#: The terminal angle, a dial every style offers.
TERMINAL_ANGLE = "roles.terminal.angle"
#: A stroke keeps at least this share of its own-settings length at either
#: end of the terminal-angle slider: an end pulled back onto its junction
#: reads a fifth of it or less (the K's arm read 106 of 583 units at +30).
KEEPS_LENGTH = 0.5


def _angle_ends(style: str):
    knob = next(dial for group in playground.describe(style)["groups"]
                for dial in group["dials"] if dial["path"] == TERMINAL_ANGLE)
    return [(style, knob["min"]), (style, knob["max"])]


def _angle_param(case):
    style, angle = case
    return pytest.param(case, id=f"{style}:angle={angle:g}")


def _edge_lengths(glyph) -> dict[str, float]:
    """Each edge's centreline length, its pieces summed."""
    import math
    out: dict[str, float] = {}
    for segment in glyph.segments:
        total = 0.0
        for cubic in segment.centerline:
            previous = cubic[0]
            for step in range(1, 17):
                t = step / 16.0
                m = 1.0 - t
                point = tuple(m * m * m * cubic[0][i]
                              + 3 * m * m * t * cubic[1][i]
                              + 3 * m * t * t * cubic[2][i]
                              + t * t * t * cubic[3][i] for i in (0, 1))
                total += math.dist(previous, point)
                previous = point
        out[segment.parent_edge] = out.get(segment.parent_edge, 0.0) + total
    return out


@pytest.mark.parametrize("case", [
    _angle_param(case) for style in playground.styles()
    for case in _angle_ends(style)])
def test_either_end_of_the_terminal_angle_draws_and_keeps_every_stroke(case):
    """The resolver holds a style's tilt off the stroke it cuts
    (``resolve._held_tilt``): at either end of the terminal-angle slider
    every letter and figure of every shipped style builds with the
    structure checks above, and every stroke keeps at least
    :data:`KEEPS_LENGTH` of its length at the style's own settings -- no
    end is pulled back onto its junction."""
    style, angle = case
    found = failures(style, {TERMINAL_ANGLE: angle})
    names = list(glyph_names())
    own = playground._genome(style, playground._key({}))
    here = playground._genome(style, playground._key({TERMINAL_ANGLE: angle}))
    before = api.resolve(corpus(), own, seed=own.seed, glyphs=names).glyphs
    after = api.resolve(corpus(), here, seed=here.seed, glyphs=names,
                        validate="none").glyphs
    for name in names:
        lengths = _edge_lengths(before[name])
        for edge, length in sorted(_edge_lengths(after[name]).items()):
            if length < KEEPS_LENGTH * lengths.get(edge, 0.0):
                found.append(f"{name}: {edge} draws {length:.0f} units of "
                             f"its own {lengths[edge]:.0f}")
    assert found == [], _report((style, {TERMINAL_ANGLE: angle}), found)


@pytest.mark.parametrize("case", [
    _angle_param(case) for style in playground.styles()
    if api.load_genome(style).renderer == "serif"
    for case in _angle_ends(style)])
def test_a_slab_stands_level_at_either_end_of_the_terminal_angle(case):
    """The serif renderer's rule 11: an end that carries a slab stands
    level on its line or plane whatever the terminal angle; the angle tilts
    only ends that carry no slab.  At either end of the slider the ends
    that take a slab are exactly those that take one at the style's own
    settings (an end standing on no limit is not carried onto one: the t's
    top), every slab on a horizontal site is level, and one that stands on
    a metric line at the style's own settings stands on it here."""
    style, angle = case
    names = list(glyph_names())

    def sites(params):
        genome = playground._genome(style, playground._key(params))
        resolved = api.resolve(corpus(), genome, seed=genome.seed,
                               glyphs=names)
        return {name: (glyph.frame, _slabs(glyph, genome))
                for name, glyph in resolved.glyphs.items()}

    own = sites({})
    found = []
    for name, (frame, slabs) in sorted(sites({TERMINAL_ANGLE: angle}).items()):
        for where in sorted(set(own[name][1]) - set(slabs)):
            found.append(f"{name}: {where} takes a slab at the style's own "
                         f"settings, none here")
        for where in sorted(set(slabs) - set(own[name][1])):
            found.append(f"{name}: {where} takes a slab here and none at "
                         f"the style's own settings")
        for where, site in sorted(slabs.items()):
            if abs(site.across[0]) <= 1e-6:
                continue                        # an upright plane: an arm's
            mine = own[name][1].get(where)
            on_own_line = (mine is not None
                           and _line_of(own[name][0], mine.node[1]) is not None)
            if abs(site.across[1]) > 1e-6 or (
                    on_own_line and _line_of(frame, site.node[1]) is None):
                found.append(f"{name}: {where}'s slab lies along "
                             f"({site.across[0]:.2f}, {site.across[1]:.2f}) at "
                             f"y {site.node[1]:.0f}, off its line")
    assert found == [], (
        f"{style} (renderer serif, seed {playground._base(style).seed}) at "
        f"terminal angle {angle:g}:\n  " + "\n  ".join(found))


#: The aperture lever, a dial every style offers.
OPENNESS = "roles.aperture.openness"
#: How much tighter than at the style's own settings a stroke may turn at
#: either end of the openness slider.  The lever moves an end along its
#: stroke or its limit; it does not reshape the curve that end closes, so no
#: stroke's tightest radius shrinks to half its own (the long-tailed e's
#: underside, closed into a point at the baseline, turned 2.6 times as tight
#: on serif-slab at 0.685, and 390 times at 1.5, before its end's tangent
#: turned with its span).
TIGHTER = 2.0
#: Strokes that turn tighter than that today, each with the setting that
#: shows it (read 2026-12-08, every style at its own renderer and seed): at
#: openness 1.5 the a's hook, opened past the x-line's reach, lies along it
#: and turns on 4-26 units into its end, and the six's and nine's ends,
#: moved along their limits, put a step in the arc (0-1 units).  Open; a fix
#: removes its entry.
TIGHT_TODAY = {("a", "hook"): "openness 1.5", ("six", "arc"): "openness 1.5",
               ("nine", "arc"): "openness 1.5"}


def _tightest(glyph) -> dict[str, float]:
    """Per edge, the largest curvature on its centreline, read at every
    piece's two ends."""
    import math
    from phene_type.resolver.geometry import curvature_at_ends
    out: dict[str, float] = {}
    for segment in glyph.segments:
        if segment.form == "line":
            continue
        for cubic in segment.centerline:
            if math.dist(cubic[0], cubic[3]) <= 1e-6:
                continue
            k = max(abs(value) for value in curvature_at_ends(cubic))
            out[segment.parent_edge] = max(out.get(segment.parent_edge, 0.0), k)
    return out


def _openness_ends(style: str):
    knob = next(dial for group in playground.describe(style)["groups"]
                for dial in group["dials"] if dial["path"] == OPENNESS)
    return [(style, knob["min"]), (style, knob["max"])]


@pytest.mark.parametrize("case", [
    pytest.param(case, id=f"{case[0]}:openness={case[1]:g}")
    for style in playground.styles() for case in _openness_ends(style)])
def test_either_end_of_the_openness_slider_keeps_every_stroke_smooth(case):
    """At either end of the aperture slider no stroke of any letter or
    figure turns more than :data:`TIGHTER` times as tight as it does at the
    style's own settings: the lever moves ends, it puts no corner in the
    curve an end closes.  The strokes in :data:`TIGHT_TODAY` are held open."""
    style, value = case
    names = list(glyph_names())
    own = playground._genome(style, playground._key({}))
    here = playground._genome(style, playground._key({OPENNESS: value}))
    before = api.resolve(corpus(), own, seed=own.seed, glyphs=names,
                         validate="none").glyphs
    after = api.resolve(corpus(), here, seed=here.seed, glyphs=names,
                        validate="none").glyphs
    found = []
    for name in names:
        mine = _tightest(before[name])
        for edge, k in sorted(_tightest(after[name]).items()):
            if (name, edge) in TIGHT_TODAY and value > 1.0:
                continue                    # held open, the slider's top
            if k > TIGHTER * mine.get(edge, float("inf")):
                found.append(f"{name}: {edge} turns on a radius of "
                             f"{1.0 / k:.0f} units against {1.0 / mine[edge]:.0f} "
                             f"at the style's own settings")
    assert found == [], (
        f"{style} (renderer {own.renderer}, seed {own.seed}) at openness "
        f"{value:g}:\n  " + "\n  ".join(found))
