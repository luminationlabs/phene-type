"""The web playground's Python side: the ``pathops`` port and ``playground``.

``site/py/`` holds two files the browser runs under Pyodide.  Neither is part
of the installed package, so they are loaded here by path, under names that
cannot shadow the real ``pathops``.

The port is checked the only way that means anything: the unmodified engine
builds every glyph of three genomes through it, each under its own renderer
(two sans under ``grotesque``, the slab under ``serif``), with the raw Skia
operations supplied by real skia-pathops (``fix_winding`` and
``keep_starting_points`` off, so everything skia-pathops layers on top is
the port's), and the
outlines must equal the build through real skia-pathops exactly.  In the
browser the raw operations come from CanvasKit instead; that half is checked
by running the page's worker under Node, not here.
"""

from __future__ import annotations

import importlib.util
import io
import re
from functools import lru_cache
from html.parser import HTMLParser
from pathlib import Path

import pathops as real_pathops
import pytest
from fontTools.ttLib import TTFont

from phene_type import api, hygiene
from phene_type.schema import loader

SITE_PY = Path(__file__).resolve().parents[1] / "site" / "py"

#: The renderer and seed each comparison runs at: the genome's own, which
#: its file states (all three state seed 0).
GENOMES = {"neutral-grotesque": ("grotesque", 0), "humanist": ("grotesque", 0),
           "serif-slab": ("serif", 0)}


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


shim = _load("site_pathops", SITE_PY / "pathops" / "__init__.py")
playground = _load("site_playground", SITE_PY / "playground.py")


class RealSkiaBackend:
    """The port's four raw operations over real skia-pathops, and nothing more."""

    def __init__(self):
        self.calls = 0

    def _path(self, verbs, points, fill):
        path = real_pathops.Path()
        index = 0
        for verb in verbs:
            if verb == shim.MOVE:
                path.moveTo(*points[index])
            elif verb == shim.LINE:
                path.lineTo(*points[index])
            elif verb == shim.QUAD:
                path.quadTo(*points[index], *points[index + 1])
            elif verb == shim.CUBIC:
                path.cubicTo(*points[index], *points[index + 1], *points[index + 2])
            elif verb == shim.CLOSE:
                path.close()
            index += shim._NPTS[verb]
        path.fillType = fill
        return path

    @staticmethod
    def _raw(path):
        verbs, points = [], []
        for verb, pts in path:
            verbs.append(int(verb))
            points += [tuple(map(float, p)) for p in pts]
        return verbs, points, int(path.fillType)

    def simplify(self, verbs, points, fill):
        self.calls += 1
        try:
            return self._raw(real_pathops.simplify(
                self._path(verbs, points, fill),
                fix_winding=False, keep_starting_points=False))
        except real_pathops.PathOpsError:
            return None

    def op(self, v1, p1, f1, v2, p2, f2, operator):
        self.calls += 1
        try:
            return self._raw(real_pathops.op(
                self._path(v1, p1, f1), self._path(v2, p2, f2),
                real_pathops.PathOp(operator),
                fix_winding=False, keep_starting_points=False))
        except real_pathops.PathOpsError:
            return None

    def bounds(self, verbs, points):
        return tuple(self._path(verbs, points, 0).bounds)

    def contains_all(self, verbs, points, fill, pts):
        path = self._path(verbs, points, fill)
        return all(path.contains(tuple(p)) for p in pts)

    def contains_each(self, verbs, points, fill, pts):
        path = self._path(verbs, points, fill)
        return [path.contains(tuple(p)) for p in pts]


@lru_cache(maxsize=None)
def corpus():
    return api.load_corpus()


def genome_of(name: str):
    return api.load_genome(loader.genome_file(name))


@lru_cache(maxsize=None)
def real_build(name: str):
    """The full build through real skia-pathops, epoch 0."""
    genome = genome_of(name)
    renderer, seed = GENOMES[name]
    assert (genome.renderer, genome.seed) == (renderer, seed)
    return api.build(corpus(), genome, renderer=renderer, seed=seed, epoch=0)


# ---------------------------------------------------------------------------
# the pathops port
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("name", sorted(GENOMES))
def test_the_port_draws_every_glyph_as_skia_pathops_does(name, monkeypatch):
    expected = real_build(name)
    monkeypatch.setattr(hygiene, "pathops", shim)
    backend = RealSkiaBackend()
    shim._set_backend(backend)
    try:
        renderer, seed = GENOMES[name]
        ported = api.build(corpus(), genome_of(name), renderer=renderer,
                           seed=seed, epoch=0)
    finally:
        shim._set_backend(None)
    assert backend.calls > 100                       # the port did the work
    assert sorted(ported.outlines) == sorted(expected.outlines)
    moved = [glyph for glyph in expected.outlines
             if ported.outlines[glyph] != expected.outlines[glyph]]
    assert moved == []


def test_the_port_says_when_it_has_no_backend():
    with pytest.raises(ImportError):                 # no Pyodide here
        shim._get_backend()


# ---------------------------------------------------------------------------
# playground
# ---------------------------------------------------------------------------

def test_styles_are_the_shipped_genomes():
    assert playground.styles() == list(api.shipped_genomes())


def test_describe_puts_the_shared_knobs_first_and_every_value_in_range():
    plain = playground.describe("neutral-grotesque")
    assert [k["path"] for k in plain["knobs"]] == [
        "playground.weight", "widths.scale", "metrics.x_height"]
    geared = playground.describe("demo-contrast")
    assert [k["path"] for k in geared["knobs"]][:2] == [
        "axes.contrast", "playground.weight"]
    assert any(d["geared"] == "contrast"
               for g in geared["groups"] for d in g["dials"])
    dials = plain["knobs"] + [d for g in plain["groups"] for d in g["dials"]]
    assert len({d["path"] for d in dials}) == len(dials)
    for dial in dials:
        assert dial["min"] <= dial["value"] <= dial["max"], dial
        assert dial["step"] > 0
    assert any(d["band"] for d in dials)             # the ledger's ranges
    assert "metrics.upm" not in {d["path"] for d in dials}


def test_a_width_stated_in_stems_is_shown_as_following_the_weight():
    dials = {d["path"]: d for g in playground.describe("neutral-grotesque")["groups"]
             for d in g["dials"]}
    assert dials["widths.i@width"]["geared"] == "weight"
    assert dials["widths.n@width"]["geared"] is None


def test_the_junction_narrowing_dial_runs_from_0_to_its_stated_top():
    """``roles.junction.taper`` has the slider the page states for it, 0 to
    0.20, starts at the style's own value, says what it does, keeps the
    ledger's band for the shade and the randomize buttons, and is labelled
    in plain words by the page."""
    path = "roles.junction.taper"
    low, high = playground.SLIDERS[path]["range"]
    assert (low, high) == (0.0, 0.20)
    for style in playground.styles():
        genome = api.load_genome(style)
        dial = {d["path"]: d for g in playground.describe(style)["groups"]
                for d in g["dials"]}[path]
        assert dial["value"] == pytest.approx(float(genome.roles["junction"]["taper"]))
        assert (dial["min"], dial["max"]) == (low, max(high, dial["value"])), style
        assert dial["doc"] and dial["band"] is not None
        assert dial["geared"] is None
    app = (SITE_PY.parent / "app.js").read_text()
    assert f'if (path === "{path}") return "Junction narrowing";' in app


def test_the_inside_corner_radius_is_offered_on_every_style_up_to_the_population():
    """The inside corner radius is a slider on every style, in the block of
    the renderer the style is written for, from 0 to the top read off the
    square-tee rows (the median of their population maxima, which no face's
    own median over its square tees passes; the last step inside it, where
    the rule check refuses past it), starting at the style's own
    value -- the class's measured 0, no shipped genome stating one -- and
    labelled in plain words by the page (decision 2026-12-13)."""
    import statistics
    from phene_type.render import grotesque
    from phene_type.schema.evidence_check import load_wide
    rows = load_wide().rows
    from phene_type.schema import envelopes
    top = statistics.median(rows[m]["max"] for m in envelopes.INSIDE_CORNER_ROWS)
    assert envelopes.inside_corner_range(load_wide()) == (0.0, top)
    assert 0.24 < top < 0.26
    for style in playground.styles():
        genome = api.load_genome(style)
        path = f"renderer_params.{genome.renderer}.fillet"
        assert playground.corner_path(style) == path
        groups = {g["kind"]: g for g in playground.describe(style)["groups"]}
        assert [d["path"] for d in groups["corners"]["dials"]] == [path], style
        dial = groups["corners"]["dials"][0]
        assert dial["value"] == grotesque.FILLET_STEMS == 0.0, style
        assert "fillet" not in (genome.renderer_params.get(genome.renderer) or {})
        assert dial["min"] == 0.0 and top - dial["step"] < dial["max"] <= top
        assert dial["band"] == [0.0, top] and dial["doc"]
        assert dial["geared"] is None
    app = (SITE_PY.parent / "app.js").read_text()
    assert "return \"Inside corner radius (stems)\";" in app


def test_turning_the_inside_corner_radius_rounds_the_corners():
    """At the slider's top the H's bar corners and the n's springing are
    drawn round, the same as a genome stating that radius draws them; a
    negative radius is refused in words."""
    import dataclasses
    style = "neutral-grotesque"
    path = playground.corner_path(style)
    top = playground._corner_dial(style)["max"]
    plain = playground.draw(style, {}, "Hn")
    round_ = playground.draw(style, {path: top}, "Hn")
    for a, b in zip(plain["glyphs"], round_["glyphs"]):
        assert a["d"] != b["d"], a["char"]
    genome = api.load_genome(style)
    stated = dataclasses.replace(genome, renderer_params={
        **genome.renderer_params, "grotesque": {"fillet": top}})
    built = api.build(api.load_corpus(), stated, renderer="grotesque",
                      seed=genome.seed, epoch=0, glyphs=["H"])
    compiled = next(g for g in built.compiled if g.name == "H")
    shift = compiled.left_sidebearing
    contours = [tuple(tuple((x + shift, y) for x, y in cubic) for cubic in c)
                for c in built.outlines["H"]]
    assert round_["glyphs"][0]["d"] == api.to_svg_path(contours)
    refused = playground.draw(style, {path: -0.1}, "H")
    assert "0 stems or more" in refused["glyphs"][0]["error"]


def test_a_moved_inside_corner_radius_under_a_showcase_renderer_says_so():
    """A showcase renderer does not read the radius; moved, the page says
    so beside the drawing and names the renderer that draws it."""
    style = "neutral-grotesque"
    path = playground.corner_path(style)
    note = playground.draw(style, {path: 0.1}, "H", "stencil")["note"]
    assert note == ("The stencil renderer does not read the inside corner "
                    "radius, so it is not drawn. Grotesque, the renderer "
                    "neutral-grotesque is written for, draws it.")
    assert playground.draw(style, {path: 0.1}, "H")["note"] is None
    assert playground.draw(style, {}, "H", "stencil")["note"] is None


def test_a_drawn_glyph_is_the_full_builds_glyph():
    expected = real_build("neutral-grotesque")
    compiled = {g.name: g for g in expected.compiled}
    drawn = playground.draw("neutral-grotesque", {}, "a€a ")
    assert drawn["missing"] == ["€"]
    assert [g["name"] for g in drawn["glyphs"]] == ["a", "space"]
    assert drawn["metrics"]["x_height"] == 518.0
    for glyph in drawn["glyphs"]:
        name = glyph["name"]
        shift = compiled[name].left_sidebearing
        contours = [tuple(tuple((x + shift, y) for x, y in cubic)
                          for cubic in contour)
                    for contour in expected.outlines.get(name, ())]
        assert glyph["d"] == api.to_svg_path(contours)
        assert glyph["advance"] == compiled[name].advance
        assert glyph["advance"] == expected.font["hmtx"][name][0]


def test_turning_a_knob_moves_the_glyph():
    before = playground.draw("neutral-grotesque", {}, "n")["glyphs"][0]
    after = playground.draw("neutral-grotesque", {"weights.stem": 100.0},
                            "n")["glyphs"][0]
    assert "error" not in after
    assert after["d"] != before["d"]


@pytest.mark.parametrize("params", [{"weights.stem": 400.0},
                                    {"tunables.hook_depth": 5.0},
                                    {"no.such.dial": 1.0},
                                    {"weights.stem": "heavy"}])
def test_a_setting_the_engine_refuses_comes_back_as_an_error(params):
    drawn = playground.draw("neutral-grotesque", params, "n")
    assert [set(g) for g in drawn["glyphs"]] == [{"char", "name", "error"}]
    assert drawn["glyphs"][0]["error"]


def test_font_is_a_whole_otf_named_as_the_visitors_build():
    data = playground.font("neutral-grotesque", {})
    font = TTFont(io.BytesIO(data))
    assert len(font.getGlyphOrder()) == len(corpus().characters) + 1
    family = font["name"].getDebugName(1)
    assert family == "PheneType neutral-grotesque Custom"
    assert "GPOS" in font                            # the download is kerned



def test_the_weight_knob_is_both_stem_weights_times_one_number():
    """The page's one weight: lowercase and capitals move together, and the
    result is the genome with its two stem weights multiplied."""
    plain = playground.draw("neutral-grotesque", {}, "aT")
    heavy = playground.draw("neutral-grotesque", {"playground.weight": 1.2}, "aT")
    for before, after in zip(plain["glyphs"], heavy["glyphs"]):
        assert before["d"] != after["d"], before["char"]
    base = api.load_genome("neutral-grotesque")
    own = {d.path: d.value for d in api.describe_genome(base)}
    both = playground.draw("neutral-grotesque", {
        "weights.stem": own["weights.stem"] * 1.2,
        "weights.cap_stem": own["weights.cap_stem"] * 1.2}, "aT")
    assert [g["d"] for g in heavy["glyphs"]] == [g["d"] for g in both["glyphs"]]
    refused = playground.draw("neutral-grotesque", {"playground.weight": 9}, "a")
    assert refused["glyphs"][0]["error"]


def test_a_font_leaves_out_a_glyph_the_engine_cannot_draw_and_says_so():
    """At the top of its turn-height dial (+0.288) the slab's f does not
    resolve (renderer serif, seed 0: its ink pass does not converge, a
    residual of 0.057 frame units); the font is built without it, and with
    every other glyph.  The neutral grotesque's caret, which at 1.4 times its
    weight took five ink passes and was left out under the cap of four,
    draws since the cap is eight (2026-12-14)."""
    report = playground.font_report("serif-slab",
                                    {"tunables.f@turn_height": 0.288})
    assert report["omitted"] == ["f"]
    font = TTFont(io.BytesIO(report["bytes"]))
    assert "f" not in font.getGlyphOrder()
    assert len(font.getGlyphOrder()) == len(corpus().characters)
    assert playground.font_report("serif-slab", {})["omitted"] == []
    assert playground.font_report("neutral-grotesque",
                                  {"playground.weight": 1.4})["omitted"] == []


# ---------------------------------------------------------------------------
# the page
# ---------------------------------------------------------------------------

SITE = SITE_PY.parent


class _Ids(HTMLParser):
    """Each element id on a page, with the ids of the elements around it."""

    VOID = {"input", "meta", "link", "br", "img", "hr"}

    def __init__(self):
        super().__init__()
        self.open: list[str | None] = []
        self.within: dict[str, list[str]] = {}

    def handle_starttag(self, tag, attrs):
        own = dict(attrs).get("id")
        if own:
            self.within[own] = [i for i in self.open if i]
        if tag not in self.VOID:
            self.open.append(own)

    def handle_endtag(self, tag):
        if tag not in self.VOID and self.open:
            self.open.pop()


def _page() -> _Ids:
    parser = _Ids()
    parser.feed((SITE / "index.html").read_text(encoding="utf-8"))
    return parser


def _rules() -> dict[str, str]:
    """The bodies of every rule for a single class or id, joined, by selector
    (media queries included)."""
    css = (SITE / "style.css").read_text(encoding="utf-8")
    rules: dict[str, str] = {}
    for selector, body in re.findall(r"(?m)^\s*([.#][\w-]+)\s*\{([^}]*)\}", css):
        rules[selector] = rules.get(selector, "") + body
    return rules


def test_the_preview_its_status_and_its_problems_stay_in_view_together():
    """The preview, the status line under it and the problems list share one
    element, and the style sheet keeps it on screen while the dials scroll:
    that element sticks, or on a wide screen the whole stage column does
    while it fits in the window (app.js puts ``stage-fits`` on the root).
    Neither is a scroll container of its own, which would take the wheel
    from the page and clip the build button's focus ring, and on paper
    nothing sticks."""
    within = _page().within
    for part in ("canvas", "status", "problems"):
        assert "viewer" in within[part], part
    for part in ("specimen", "build"):
        assert "viewer" not in within[part], part
    rules = _rules()
    assert "position: sticky" in rules[".viewer"]
    for selector in (".stage", ".viewer"):
        assert "overflow" not in rules[selector] and "max-height" not in rules[selector]
    css = (SITE / "style.css").read_text(encoding="utf-8")
    assert re.search(r"\.stage-fits \.stage\s*\{[^}]*position:\s*sticky", css)
    assert re.search(r"\.stage-fits \.viewer\s*\{[^}]*position:\s*static", css)
    printed = css.split("@media print", 1)[1]
    assert re.search(r"\.stage-fits \.stage[^{]*\{[^}]*position:\s*static", printed)
    app = (SITE / "app.js").read_text(encoding="utf-8")
    assert 'toggle("stage-fits"' in app


class _Tags(HTMLParser):
    """Each element with an id or a class: its tag and its attributes."""

    def __init__(self):
        super().__init__()
        self.by_class: dict[str, list[tuple[str, dict]]] = {}

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        for name in (attrs.get("class") or "").split():
            self.by_class.setdefault(name, []).append((tag, attrs))


def test_no_landmark_or_live_region_depends_on_display_contents():
    """On a narrow screen the stage is ``display: contents``, which older
    WebKit and Chromium drop from the accessibility tree with whatever role
    or label it carries.  So the stage is a plain div, and the labelled
    region is the preview (the viewer), which is never ``display: contents``.
    """
    css = (SITE / "style.css").read_text(encoding="utf-8")
    hidden = set(re.findall(r"([.#][\w-]+)\s*\{[^}]*display:\s*contents", css))
    assert hidden == {".stage"}
    tags = _Tags()
    tags.feed((SITE / "index.html").read_text(encoding="utf-8"))
    [(tag, attrs)] = tags.by_class["stage"]
    assert tag == "div" and not {"role", "aria-label", "aria-labelledby"} & set(attrs)
    [(tag, attrs)] = tags.by_class["viewer"]
    assert tag == "section" and attrs.get("aria-label")
    [(tag, attrs)] = tags.by_class["status"]
    assert attrs.get("role") == "status"


# ---------------------------------------------------------------------------
# randomize
# ---------------------------------------------------------------------------

def _dials(style: str) -> dict[str, dict]:
    info = playground.describe(style)
    return {d["path"]: d for d in
            info["knobs"] + [d for g in info["groups"] for d in g["dials"]]}


def _randomized(path: str, dials: dict) -> bool:
    """Whether the randomize buttons may move this dial."""
    dial = dials[path]
    if dial["geared"] or path in playground.WEIGHT_DRIVES:
        return False
    return (path.startswith(("axes.", "playground."))
            or path in playground.MAIN_DIALS
            or path.split(".", 1)[0] in playground.RANDOMIZED)


def test_a_nudge_moves_each_letter_shape_dial_a_little_and_stays_in_its_band():
    style = "neutral-grotesque"
    dials = _dials(style)
    params = playground.randomize(style, {}, "nudge", 1)
    assert params == playground.randomize(style, {}, "nudge", 1)   # the seed fixes it
    assert params != playground.randomize(style, {}, "nudge", 2)
    assert len(params) > 50
    for path, value in params.items():
        dial = dials[path]
        assert _randomized(path, dials), path
        assert dial["min"] <= value <= dial["max"], path
        band = playground._band(dial)
        span = (band[1] - band[0]) if band else (dial["max"] - dial["min"])
        assert abs(value - dial["value"]) <= playground.NUDGE * span + dial["step"], path
        if band:
            low, high = min(band[0], dial["value"]), max(band[1], dial["value"])
            assert low <= value <= high, path


def test_a_nudge_starts_from_the_current_settings():
    style = "neutral-grotesque"
    dials = _dials(style)
    path = "metrics.x_height"
    start = dials[path]["value"] + 20.0
    moved = playground.randomize(style, {path: start}, "nudge", 3)
    band = playground._band(dials[path])
    reach = playground.NUDGE * ((band[1] - band[0]) if band
                                else dials[path]["max"] - dials[path]["min"])
    assert abs(moved.get(path, dials[path]["value"]) - start) <= reach + dials[path]["step"]


def _on_step(value: float, step: float) -> bool:
    return abs(value / step - round(value / step)) < 1e-6


def test_every_randomized_value_is_a_position_its_slider_can_show():
    """A value off the slider's step grid puts the thumb and the number box
    at odds; a nudge clamped to a band edge used to land there (every shipped
    style, randomize seeds 0-9, both ways)."""
    for style in playground.styles():
        dials = _dials(style)
        for seed in range(10):
            for how in ("nudge", "surprise"):
                for path, value in playground.randomize(style, {}, how, seed).items():
                    dial = dials[path]
                    assert _on_step(value, dial["step"]), (style, how, seed, path, value)
                    assert dial["min"] <= value <= dial["max"], (style, path, value)


def test_a_nudge_from_beyond_the_slider_moves_no_further_than_its_reach():
    """A number typed past the slider's end stays where it is or comes back
    toward the slider by at most the nudge's reach; it never jumps to the
    slider's end and never moves further out.  A surprise puts it back on
    the slider."""
    style = "neutral-grotesque"
    dials = _dials(style)
    path = "metrics.x_height"
    dial = dials[path]
    band = playground._band(dial)
    reach = playground.NUDGE * ((band[1] - band[0]) if band
                                else dial["max"] - dial["min"])
    for start in (dial["max"] + 200.0, dial["min"] - 200.0):
        for seed in range(12):
            moved = playground.randomize(style, {path: start}, "nudge", seed)[path]
            assert abs(moved - start) <= reach + 1e-9, (start, seed, moved)
            assert _on_step(moved, dial["step"])
            if start > dial["max"]:
                assert moved <= start
            else:
                assert moved >= start
        bold = playground.randomize(style, {path: start}, "surprise", 0)
        assert dial["min"] <= bold.get(path, dial["value"]) <= dial["max"]


def test_randomize_drops_a_path_the_style_has_no_dial_for():
    """A path left over from another style would make every glyph refused
    ("genome ... has no dial ..."); randomize does not carry it into the new
    settings, and keeps the paths the style does have."""
    area = _dials("neutral-grotesque")["spacing.area"]
    kept = area["value"] + 3 * area["step"]
    out = playground.randomize("neutral-grotesque",
                               {"axes.contrast": 0.9, "no.such.dial": 1.0,
                                "spacing.area": kept}, "nudge", 1)
    assert "axes.contrast" not in out and "no.such.dial" not in out
    assert out["spacing.area"] == kept
    drawn = playground.draw("neutral-grotesque", out, "n")
    assert "error" not in drawn["glyphs"][0]


def _span(lo_hi, dial):
    """A surprise span as the dial's own values, widened by half a step for
    the slider's grid."""
    low, high = lo_hi
    if dial["path"] == "metrics.x_height":
        low, high = low * dial["value"], high * dial["value"]
    return low - dial["step"] / 2, high + dial["step"] / 2


def test_surprise_draws_the_main_knobs_across_their_measured_spans():
    """Each main knob lands inside its span in SURPRISE_KNOBS, and over 40
    presses it reaches into both outer fifths of it: the boldness is there."""
    for style in ("neutral-grotesque", "demo-contrast"):
        dials = _dials(style)
        knobs = [d["path"] for d in playground.describe(style)["knobs"]]
        seen = {path: [] for path in knobs}
        for seed in range(40):
            out = playground.randomize(style, {}, "surprise", seed)
            for path in knobs:
                seen[path].append(out.get(path, dials[path]["value"]))
        for path, values in seen.items():
            key = "axes." if path.startswith("axes.") else path
            low, high = _span(playground.SURPRISE_KNOBS[key], dials[path])
            assert all(low <= v <= high for v in values), (style, path)
            fifth = (high - low) / 5
            assert min(values) < low + fifth and max(values) > high - fifth, (style, path)


#: Dials a surprise held at the style's value until the engine drew them
#: cleanly; the hold is exercised on them below.
ONCE_HELD = ("roles.aperture.openness", "roles.bowl.attach_inset")


def test_surprise_holds_no_dial_now_and_draws_the_once_held_ones():
    """Nothing is held: the aperture and the bowl's attachment are drawn by
    a surprise like any other dial, one without a band and one with."""
    assert playground.SURPRISE_HELD == frozenset()
    style = "neutral-grotesque"
    dials = _dials(style)
    moved = {path: set() for path in ONCE_HELD}
    for seed in range(12):
        out = playground.randomize(style, {}, "surprise", seed)
        for path in ONCE_HELD:
            moved[path].add(out.get(path, dials[path]["value"]))
    assert all(len(values) > 3 for values in moved.values()), moved


@pytest.mark.parametrize("hold", [(), ONCE_HELD])
def test_surprise_draws_a_banded_dial_inside_its_band_near_the_style(
        hold, monkeypatch):
    """A dial with a measured band stays inside it, within SURPRISE_BAND_REACH
    of the band's width from the style's own value; one without a band (other
    than a width) within SURPRISE_UNBANDED of its slider; a held dial keeps
    the value it was given."""
    monkeypatch.setattr(playground, "SURPRISE_HELD", frozenset(hold))
    style = "neutral-grotesque"
    dials = _dials(style)
    knobs = {d["path"] for d in playground.describe(style)["knobs"]}
    held = sorted(playground.SURPRISE_HELD)
    given = {path: dials[path]["value"] + 2 * dials[path]["step"] for path in held}
    banded = 0
    for seed in range(12):
        out = playground.randomize(style, given, "surprise", seed)
        for path in held:
            assert out[path] == given[path], path
        for path, value in out.items():
            dial = dials[path]
            if path in knobs or path in held or playground._together(path):
                continue
            own, step = dial["value"], dial["step"]
            band = playground._band(dial)
            if band:
                banded += 1
                reach = playground.SURPRISE_BAND_REACH * (band[1] - band[0])
                assert band[0] - step <= value <= band[1] + step, (path, value)
                assert abs(value - own) <= reach + step, (path, value)
            else:
                reach = playground.SURPRISE_UNBANDED * (dial["max"] - dial["min"])
                assert abs(value - own) <= reach + step, (path, value)
    assert banded > 50


def test_surprise_moves_the_widths_of_single_letters_together():
    """Every width of a single letter moves by one shared factor and a small
    difference of its own: the ratios between two letters' widths stay within
    twice SURPRISE_WIDTHS_ALONE of the style's, and over presses the shared
    factor goes both ways."""
    style = "neutral-grotesque"
    dials = _dials(style)
    widths = [p for p, d in dials.items() if playground._together(p)
              and _randomized(p, dials)]
    assert len(widths) > 20
    alone = playground.SURPRISE_WIDTHS_ALONE
    shared = []
    for seed in range(10):
        out = playground.randomize(style, {}, "surprise", seed)
        factors = [out.get(p, dials[p]["value"]) / dials[p]["value"] for p in widths
                   if dials[p]["value"] > 0.3]        # where a step is a small share
        assert max(factors) / min(factors) < (1 + alone) / (1 - alone) + 0.02, seed
        shared.append(sum(factors) / len(factors))
    assert min(shared) < 0.99 and max(shared) > 1.01


def test_a_surprise_eased_back_comes_toward_the_style_on_the_slider_grid():
    """Strength scales a surprise's distance from the style: every dial is no
    further from the style's own value at a smaller strength, on the same
    side of it, on its step grid, and strength 0 is the style itself."""
    for style in ("neutral-grotesque", "demo-contrast"):
        dials = _dials(style)
        for seed in (0, 3, 11):
            ladder = [playground.randomize(style, {}, "surprise", seed, s)
                      for s in (1.0, 0.5, 0.25, 0.0)]
            assert ladder[0] == playground.randomize(style, {}, "surprise", seed)
            assert ladder[1] == playground.randomize(style, {}, "surprise", seed, 0.5)
            assert ladder[-1] == {}
            for path in ladder[0]:
                own, step = dials[path]["value"], dials[path]["step"]
                moves = [s.get(path, own) - own for s in ladder]
                for bigger, smaller in zip(moves, moves[1:]):
                    assert abs(smaller) <= abs(bigger) + 1e-9, (style, seed, path, moves)
                    assert smaller * bigger >= 0, (style, seed, path, moves)
                for s in ladder:
                    if path in s:
                        assert _on_step(s[path], step), (style, path, s[path])
            half = sum(abs(ladder[1].get(p, dials[p]["value"]) - dials[p]["value"])
                       / (dials[p]["max"] - dials[p]["min"]) for p in ladder[0])
            full = sum(abs(ladder[0][p] - dials[p]["value"])
                       / (dials[p]["max"] - dials[p]["min"]) for p in ladder[0])
            assert 0.35 * full < half < 0.65 * full


def test_strength_zero_keeps_what_a_surprise_leaves_alone():
    area = _dials("neutral-grotesque")["spacing.area"]
    kept = {"spacing.area": area["value"] + 3 * area["step"]}
    assert playground.randomize("neutral-grotesque", kept, "surprise", 4, 0.0) == kept


@pytest.mark.parametrize("strength", (-0.1, 1.5))
def test_a_strength_outside_0_to_1_is_refused(strength):
    with pytest.raises(ValueError):
        playground.randomize("neutral-grotesque", {}, "surprise", 0, strength)


def test_a_surprise_eased_back_as_the_page_does_draws_the_specimen():
    """The page's back-off -- strength 1, then halved while a glyph of the
    specimen is refused, at most twice -- ends with every glyph of
    Handgloves drawn (renderer grotesque, neutral-grotesque at seed 0,
    randomize seeds 0-3)."""
    for seed in range(4):
        strength = 1.0
        for _ in range(3):
            params = playground.randomize("neutral-grotesque", {}, "surprise", seed,
                                          strength)
            drawn = playground.draw("neutral-grotesque", params, "Handgloves")
            refused = [g["char"] for g in drawn["glyphs"] if "error" in g]
            if not refused:
                break
            strength /= 2
        assert refused == [], seed


def test_randomize_leaves_driven_dials_to_what_drives_them():
    """A dial an axis gears follows the axis, a width stated in stems follows
    the stem weight, and the two stem weights are the page's weight knob:
    each is left out of the result (a hand-set value there is dropped), and
    spacing, kerning and the tunables keep what the visitor gave them."""
    style = "demo-contrast"
    dials = _dials(style)
    geared = next(p for p, d in dials.items() if d["geared"] == "contrast")
    stems = next(p for p, d in dials.items() if d["geared"] == "weight")
    kept = {"spacing": None, "kerning": None, "tunables": None}
    for path, dial in dials.items():
        block = path.split(".", 1)[0]
        if block in kept and kept[block] is None:
            kept[block] = path
    given = {geared: dials[geared]["value"] + dials[geared]["step"] * 5,
             stems: dials[stems]["value"] + dials[stems]["step"] * 5,
             "weights.stem": dials["weights.stem"]["value"] + 10.0}
    given.update({path: dials[path]["value"] + dials[path]["step"] * 3
                  for path in kept.values()})
    for how in ("nudge", "surprise"):
        out = playground.randomize(style, given, how, 7)
        assert geared not in out and stems not in out and "weights.stem" not in out
        for path in kept.values():
            assert out[path] == given[path], path
        assert "axes.contrast" in out or how == "nudge"


def test_nudged_settings_draw():
    """A nudge stays where the engine draws: Handgloves with no refusal
    (renderer grotesque, seed 0, randomize seeds 0-3)."""
    for seed in range(4):
        params = playground.randomize("neutral-grotesque", {}, "nudge", seed)
        drawn = playground.draw("neutral-grotesque", params, "Handgloves")
        assert [g["char"] for g in drawn["glyphs"] if "error" in g] == [], seed


def test_randomize_names_its_two_ways():
    with pytest.raises(ValueError):
        playground.randomize("neutral-grotesque", {}, "wild", 0)


def test_the_page_offers_both_ways_as_buttons_the_worker_answers():
    """Two labelled buttons in the controls, each sending one of the two ways
    to the worker, which hands them to ``playground.randomize``."""
    page = (SITE / "index.html").read_text(encoding="utf-8")
    for button, text in (("nudge", "Nudge"), ("surprise", "Surprise me")):
        assert re.search(rf'<button id="{button}" type="button"[^>]*>{text}</button>',
                         page), button
    app = (SITE / "app.js").read_text(encoding="utf-8")
    assert 'randomize("nudge")' in app and 'randomize("surprise")' in app
    worker = (SITE / "worker.js").read_text(encoding="utf-8")
    assert re.search(r'call\("randomize", msg\.style, msg\.params, msg\.how, msg\.seed,'
                     r'\s+msg\.strength \?\? 1\)', worker)


# ---------------------------------------------------------------------------
# renderers
# ---------------------------------------------------------------------------

def _offered() -> dict[str, dict]:
    return {r["name"]: r for r in playground.renderers()}


def test_the_renderers_are_the_styles_own_then_every_showcase_one():
    """The standard renderers the styles name first, then every showcase
    renderer the engine registers, so a new one is not left off the page
    unnoticed.  monoline (a skeleton check) is not offered, and a standard
    renderer no style names is not either."""
    offered = playground.renderers()
    names = [r["name"] for r in offered]
    own = sorted({api.load_genome(style).renderer
                  for style in playground.styles()})
    assert "grotesque" in own
    assert names == own + list(api.renderers.showcase())
    for renderer in offered:
        assert renderer["tier"] == api.renderers.describe(renderer["name"]).tier
        assert renderer["doc"] and renderer["label"]
        if renderer["tier"] == "standard":
            assert renderer["options"] == []
    assert [r["tier"] for r in offered[:len(own)]] == ["standard"] * len(own)
    assert "monoline" not in names


def test_each_style_is_drawn_by_its_own_renderer():
    """Rule, 2026-12-07: with no renderer given, a style is drawn by the
    renderer its genome names, glyph for glyph as the engine draws it, and
    its font keeps the plain name."""
    for style in playground.styles():
        genome = api.load_genome(style)
        assert playground.own_renderer(style) == genome.renderer
        expected = api.build(corpus(), genome, renderer=genome.renderer,
                             seed=genome.seed, epoch=0, glyphs=["n"])
        compiled = next(g for g in expected.compiled if g.name == "n")
        contours = [tuple(tuple((x + compiled.left_sidebearing, y)
                                for x, y in cubic) for cubic in contour)
                    for contour in expected.outlines["n"]]
        drawn = playground.draw(style, {}, "n")["glyphs"][0]
        assert drawn["d"] == api.to_svg_path(contours), style
        assert drawn["advance"] == compiled.advance, style
        assert playground.draw(style, {}, "n", genome.renderer)["glyphs"][0] == drawn


def test_a_standard_renderer_draws_only_the_styles_written_for_it():
    """serif on a sans style, or grotesque on a serif one, is refused in
    words; a showcase renderer draws any style."""
    for style in playground.styles():
        own = playground.own_renderer(style)
        for other in ("grotesque", "serif"):
            if other == own:
                continue
            drawn = playground.draw(style, {}, "n", other)
            assert "draws only the styles written for it" in \
                drawn["glyphs"][0]["error"], (style, other)
            with pytest.raises(ValueError, match="written for it"):
                playground.font_report(style, {}, other)


def test_each_renderers_options_are_its_own_with_its_own_defaults():
    """Every option a showcase renderer reads is offered, with the default
    and the lower limit the renderer module states."""
    from phene_type.render import broadnib, handdrawn, inline, stencil
    modules = {"broadnib": broadnib, "handdrawn": handdrawn,
               "inline": inline, "stencil": stencil}
    offered = _offered()
    for name, module in modules.items():
        options = {o["key"]: o for o in offered[name]["options"]}
        assert tuple(options) == module.OPTIONS, name
        for option in options.values():
            assert option["label"] and option["doc"], option
            if option["kind"] == "range":
                assert option["min"] <= option["value"] <= option["max"], option
                assert option["step"] > 0
            elif option["kind"] == "seed":
                assert (option["min"], option["max"]) == module.SEED_RANGE
    defaults = {(name, o["key"]): o for name, r in offered.items()
                for o in r["options"]}
    assert defaults[("broadnib", "nib_width")]["value"] == broadnib.NIB_WIDTH_STEMS
    assert defaults[("broadnib", "nib_thickness")]["value"] == broadnib.NIB_THICKNESS_STEMS
    assert defaults[("broadnib", "nib_angle")]["value"] == broadnib.NIB_ANGLE
    assert defaults[("handdrawn", "wobble")]["value"] == handdrawn.DEFAULT_WOBBLE
    assert defaults[("handdrawn", "seed")]["value"] == 0
    assert defaults[("inline", "inline_width")]["value"] == inline.INLINE_WIDTH
    assert defaults[("inline", "end_gap")]["value"] == inline.END_GAP
    assert defaults[("inline", "min_weight")]["value"] == inline.MIN_WEIGHT
    assert defaults[("inline", "min_span")]["value"] == inline.MIN_SPAN
    assert defaults[("stencil", "bridge")]["value"] == stencil.BRIDGE_STEMS
    assert defaults[("stencil", "bridge")]["min"] >= stencil.BRIDGE_MIN_STEMS
    bridges = defaults[("stencil", "bridges")]
    assert [c[0] for c in bridges["choices"]] == list(stencil.BRIDGES)
    assert bridges["value"] == "both"


def test_every_slider_end_is_a_value_its_renderer_accepts():
    """Both ends of every option's slider, every choice and both ends of the
    seed pass the renderer's own checks: a glyph may be refused there for
    its shape, never for the value (an n of neutral-grotesque)."""
    for renderer in playground.renderers():
        for option in renderer["options"]:
            if option["kind"] == "choice":
                ends = [c[0] for c in option["choices"]]
            else:
                ends = [option["min"], option["max"]]
            for end in ends:
                drawn = playground.draw("neutral-grotesque", {}, "n",
                                        renderer["name"], {option["key"]: end})
                error = drawn["glyphs"][0].get("error", "")
                assert "must be" not in error and "option" not in error, (
                    renderer["name"], option["key"], end, error)


#: A moved option per showcase renderer, as the page sends it.
MOVED = {"broadnib": {"nib_angle": 60.0}, "handdrawn": {"seed": 3},
         "inline": {"inline_width": 0.3}, "stencil": {"bridges": "top"}}


@pytest.mark.parametrize("renderer", sorted(MOVED))
def test_a_showcase_renderer_draws_the_specimen_and_its_option_moves_it(renderer):
    """Handgloves in neutral-grotesque (seed 0): every glyph drawn, unlike
    grotesque's drawing, and moved again by the option."""
    plain = playground.draw("neutral-grotesque", {}, "Handgloves")
    drawn = playground.draw("neutral-grotesque", {}, "Handgloves", renderer)
    moved = playground.draw("neutral-grotesque", {}, "Handgloves", renderer,
                            MOVED[renderer])
    for result in (drawn, moved):
        assert [g["char"] for g in result["glyphs"] if "error" in g] == []
    assert [g["d"] for g in drawn["glyphs"]] != [g["d"] for g in plain["glyphs"]]
    assert [g["d"] for g in moved["glyphs"]] != [g["d"] for g in drawn["glyphs"]]


@pytest.mark.parametrize("renderer", sorted(MOVED))
def test_a_showcase_font_is_whole_and_named_for_its_renderer(renderer):
    report = playground.font_report("neutral-grotesque", {}, renderer,
                                    MOVED[renderer])
    assert report["omitted"] == []
    font = TTFont(io.BytesIO(report["bytes"]))
    assert len(font.getGlyphOrder()) == len(corpus().characters) + 1
    family = f"PheneType neutral-grotesque {renderer.capitalize()} Custom"
    assert font["name"].getDebugName(1) == family == report["family"]
    assert report["file"] == f"PheneType-neutral-grotesque-{renderer}-custom.otf"


def test_the_styles_own_renderer_keeps_the_plain_name():
    for renderer in ("grotesque", None):
        report = playground.font_report("neutral-grotesque", {}, renderer, {})
        assert report["family"] == "PheneType neutral-grotesque Custom"
        assert report["file"] == "PheneType-neutral-grotesque-custom.otf"


def test_a_nib_in_stems_is_the_engines_own_default_and_follows_the_weight():
    """The page sizes the nib in stems; at the default it draws exactly what
    the engine's own default draws, at the style's weight and at another."""
    for params in ({}, {"playground.weight": 1.2}):
        own = playground.draw("neutral-grotesque", params, "n", "broadnib")
        said = playground.draw("neutral-grotesque", params, "n", "broadnib",
                               {"nib_width": 1.25, "nib_thickness": 0.08})
        assert said["glyphs"][0]["d"] == own["glyphs"][0]["d"], params


@pytest.mark.parametrize("renderer, options", [
    ("monoline", {}), ("no-such-renderer", {}), ("serif", {}),
    ("stencil", {"bridgez": 1.0}), ("grotesque", {"bridge": 1.0}),
    ("stencil", {"bridges": "middle"}), ("broadnib", {"nib_width": 0.0}),
    ("handdrawn", {"seed": 2.5}), ("handdrawn", {"wobble": 2.0}),
    ("inline", {"inline_width": "wide"}),
])
def test_an_unknown_renderer_or_a_bad_option_is_refused_cleanly(renderer, options):
    """Each glyph says why; the font build raises a ValueError."""
    drawn = playground.draw("neutral-grotesque", {}, "Hn", renderer, options)
    assert [set(g) for g in drawn["glyphs"]] == [{"char", "name", "error"}] * 2
    assert all(g["error"] for g in drawn["glyphs"])
    with pytest.raises(ValueError):
        playground.font_report("neutral-grotesque", {}, renderer, options)


def test_the_page_offers_the_renderer_as_a_second_menu_the_worker_passes_on():
    page = (SITE / "index.html").read_text(encoding="utf-8")
    assert re.search(r'<label for="renderer">Renderer</label>\s*'
                     r'<select id="renderer" disabled aria-describedby="renderer-hint">',
                     page)
    assert 'id="renderer-hint"' in page
    assert re.search(r'id="renderer-options" role="group"\s+'
                     r'aria-labelledby="renderer-options-label" hidden', page)
    worker = (SITE / "worker.js").read_text(encoding="utf-8")
    assert 'call("draw", msg.style, msg.params, ch, msg.renderer, msg.options)' in worker
    assert 'call("renderers", "[]")' in worker
    assert "playground.font_report(style, json.loads(params), renderer," in worker


# ---------------------------------------------------------------------------
# the page draws what is selected or says why it does not (rule, 2026-12-07)
# ---------------------------------------------------------------------------

def _offered_to(style: str) -> list[str]:
    return [playground.own_renderer(style)] + [
        r["name"] for r in playground.renderers() if r["tier"] == "showcase"]


def test_every_offered_style_and_renderer_draws_as_selected_or_says_why():
    """For every style and every renderer the page offers it, the draw
    result carries the drawing and either no note (the drawing is the
    selection) or a note saying what is not drawn and which renderer draws
    it; never a drawing that silently drops what the style is written
    for.  The note is the one ``describe`` gives the page for that pair."""
    for style in playground.styles():
        own = playground.own_renderer(style)
        notes = playground.describe(style)["notes"]
        assert sorted(notes) == sorted(_offered_to(style)), style
        for renderer in _offered_to(style):
            drawn = playground.draw(style, {}, "n", renderer)
            assert drawn["glyphs"][0].get("d"), (style, renderer)
            assert drawn["note"] == notes[renderer], (style, renderer)
            adds = playground.RENDERERS[own]["adds"]
            loses = (renderer != own and adds is not None
                     and playground.RENDERERS[renderer]["builds_on"] != own)
            if loses:
                assert f"{style}'s {adds} are not drawn" in drawn["note"]
                assert own.capitalize() in drawn["note"]
            else:
                assert drawn["note"] is None, (style, renderer)


def test_a_serif_style_under_a_showcase_renderer_is_told_its_serifs_are_not_drawn():
    """The condition is the genome's own renderer and what the showcase
    renderer builds on, not a style's name: serif-slab (written for serif)
    under stencil is told; under serif, and a sans style under stencil, not."""
    note = playground.draw("serif-slab", {}, "n", "stencil")["note"]
    assert note == ("The stencil renderer cuts into the grotesque letter, so "
                    "serif-slab's serifs are not drawn. Serif, the renderer "
                    "serif-slab is written for, draws them.")
    assert playground.draw("serif-slab", {}, "n")["note"] is None
    assert playground.draw("neutral-grotesque", {}, "n", "stencil")["note"] is None


def test_what_each_renderer_builds_on_is_what_its_module_draws_on():
    """``builds_on`` is a statement the page's notes rest on: inline and
    stencil draw on the grotesque body, broadnib and handdrawn import no
    other renderer's body and draw their own strokes."""
    import inspect
    from phene_type.render import broadnib, handdrawn, inline, stencil
    for module in (inline, stencil):
        name = module.__name__.rsplit(".", 1)[1]
        assert playground.RENDERERS[name]["builds_on"] == "grotesque"
        assert "grotesque." in inspect.getsource(module)
    for module in (broadnib, handdrawn):
        name = module.__name__.rsplit(".", 1)[1]
        assert playground.RENDERERS[name]["builds_on"] is None
        assert "render import grotesque" not in inspect.getsource(module)
        assert "grotesque.render(" not in inspect.getsource(module)


def test_a_refusal_is_said_in_plain_words():
    """A glyph the engine cannot draw says why without the engine's own
    terms: neutral-grotesque's g with its stem at 240 units (renderer
    grotesque, seed 0) runs its strokes together into a space the letter
    keeps open, and a tunable set far past its measured envelope is a dial
    set past the measured range.  (Until 2026-12-09 the first case was
    serif-slab's s at weight 1.4, width 0.7 and the shortest x-height; it
    draws since a folded rail is cut back to its envelope.)"""
    internal = ("hygiene", "rasteriz", "resolve", "tunable", "envelope",
                "Error")
    drawn = playground.draw("neutral-grotesque", {"weights.stem": 240}, "g")
    error = drawn["glyphs"][0]["error"]
    assert error == ("its strokes would run together and close off a space "
                     "the letter keeps open")
    dial = next(d for g in playground.describe("serif-slab")["groups"]
                if g["kind"] == "tunables" for d in g["dials"])
    refused = playground.draw("serif-slab",
                              {dial["path"]: dial["max"] + 10.0}, "n")
    told = refused["glyphs"][0]["error"]
    assert told in ("a dial is set past the range measured across the "
                    "reference typefaces for this letter",
                    "these settings break one of the style's rules"), told
    for message in (error, told):
        assert not any(word in message for word in internal), message


def test_the_canvaskit_digests_are_pinned_for_the_version_the_worker_loads():
    """``site/engine-digests.json`` gives a SHA-384 for each CanvasKit file the
    worker runs, for the CanvasKit version ``site/worker.js`` pins; whether
    they are that version's digests is checked against the fetched engine
    (``tests/test_site_load.py``)."""
    import json
    record = json.loads((SITE / "engine-digests.json").read_text(encoding="utf-8"))
    worker = (SITE / "worker.js").read_text(encoding="utf-8")
    pinned, = re.findall(r'const CANVASKIT_BASE = "[^"]*/canvaskit-wasm@([^/"]+)/bin/";', worker)
    entry = record["canvaskit-wasm"]
    assert entry["version"] == pinned
    for name in ("canvaskit.js", "canvaskit.wasm"):
        assert re.fullmatch(r"sha384-[A-Za-z0-9+/]{64}", entry[name]), name
        assert f'"{name}"' in worker, name
