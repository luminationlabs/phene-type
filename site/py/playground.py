"""The Python half of the web playground: describe a style, draw glyphs, build a font.

The page's Web Worker imports this module under Pyodide; the tests import it
natively.  It touches nothing but ``phene_type.api`` (and, in one place, the
engine's error type for a failed rule check, in another the showcase
renderers' modules for their options' defaults, and in a third the tunable
envelopes and the spacing solver's condition, for the sliders' per-style
limits), it imports no JavaScript, and
every function returns plain data -- ``bytes`` for the font, JSON-ready
dictionaries and lists for everything else.

A visitor's settings arrive as ``params``: a mapping of dotted dial paths to
numbers, exactly what :meth:`Genome.with_params` takes.  An empty mapping is
the style as it ships.

The renderer is a second choice beside the style: ``renderer`` names one of
:func:`renderers` and ``options`` maps that renderer's option keys to values,
again only the ones moved from the default.  Each style is drawn by its own
renderer, the standard one its genome names (:func:`own_renderer`), unless a
showcase renderer is asked for; a showcase renderer draws any style, and a
standard renderer draws only the styles written for it (rule, 2026-12-07).

The functions:

* :func:`styles` -- the shipped genome names (a genome is a style file);
* :func:`describe` -- the dials of one style, with slider ranges;
* :func:`own_renderer` -- the standard renderer a style is written for;
* :func:`renderers` -- the renderers the page offers, and their options;
* :func:`draw` -- SVG outlines and advance widths for the characters of a
  text, one build per character, so the page can call it one character at a
  time and drop work that a newer setting has made stale;
* :func:`randomize` -- new settings for many dials at once;
* :func:`font` -- the whole font as OTF bytes.
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
import math
from functools import lru_cache
from typing import NamedTuple

from phene_type import api

#: Blocks in the order the page lists them, with the heading each one gets.
#: ``corners`` holds the inside corner radius, which a genome states in its
#: renderer's block (:data:`CORNER_KEY`).
GROUPS = (
    ("weights", "Weights"),
    ("metrics", "Vertical metrics"),
    ("widths", "Widths"),
    ("roles", "Roles, lowercase and figures"),
    ("cap_roles", "Roles, capitals"),
    ("counters", "Counters"),
    ("corners", "Inside corners"),
    ("spacing", "Spacing"),
    ("kerning", "Kerning"),
    ("tunables", "Tunables (offsets from the ledger's neutral)"),
)

#: The page's own knob: one weight for the whole font.  The genome states two
#: stem weights, one for glyphs on the x-height frame and one for capitals and
#: figures, and turning either alone makes a font whose halves disagree.  This
#: multiplies both, keeping the ratio the style chose; it is not a genome
#: dial, and :func:`_genome` turns it into the two that are.
WEIGHT = "playground.weight"
WEIGHT_DRIVES = ("weights.stem", "weights.cap_stem")
#: The top of the range is where the engine still draws every letter of every
#: shipped style: past 1.4 an f, a j or a g stops resolving on one style or
#: another.  The caret, which from about 1.2 took more ink passes than the
#: resolver allowed, draws to 1.4 since the cap is eight (2026-12-14).
WEIGHT_RANGE = (0.4, 1.4)

#: Dials shown as the main knobs after the style's own axes, when it has them.
MAIN_DIALS = ("widths.scale", "metrics.x_height")

#: How many characters a downloaded font may leave out before the build is
#: reported as failed (see :func:`font_report`).
MAX_OMITTED = 6

#: Numeric genome values that are not design dials and get no slider.
NOT_DIALS = frozenset({"metrics.upm"})

#: Dials whose slider the page states itself, with a line saying what the
#: dial does.  ``roles.junction.taper`` is the share of its width a stroke
#: sheds as it reaches a joint; at a crossing both strokes shed it, so a
#: stem drawn through a bar is narrower at the bar's edge (on
#: ``neutral-grotesque``, renderer grotesque, the t's stem there is 0.97 of
#: a stem at 0.05, 0.89 at 0.15 and 0.86 at 0.20).  The slider runs from 0,
#: the full width into every joint, to 0.20.  The ledger's band for the dial,
#: 0.105 to 0.344, is one minus `font_junction_over_naive_ratio`, which reads
#: the ink in a window at the n's, m's, h's and u's joints against a naive
#: stem-and-arch model, not this relief; it is still drawn on the slider and
#: still bounds what a nudge or a surprise does.
SLIDERS = {
    "roles.junction.taper": {
        "range": (0.0, 0.20),
        "doc": "How much of its width a stroke sheds where it meets or "
               "crosses another; 0 keeps the full width into the joint.",
    },
}

#: The inside corner radius: how round the white corner is where a stroke
#: ends on another's side (the H's bar, the n's arch leaving its stem, the
#: K's crotch), in stems, as the grotesque body draws it -- under the
#: ``grotesque`` renderer and under ``serif``, which draws that body.  A
#: genome states it as ``renderer_params.<renderer>.fillet``; one that states
#: none draws its class's measured value, the renderer's ``FILLET_STEMS``
#: (0 in every class, 2026-12-13).  The page offers it on every style written
#: for such a renderer, from 0 to the last step inside the population's range, the one the
#: rule check holds a stated radius to (:func:`_corner_top`), and the slider
#: starts at the style's own value.
CORNER_KEY = "fillet"
#: The renderers whose letter reads the inside corner radius.
CORNER_RENDERERS = ("grotesque", "serif")
CORNER_DOC = ("How round the inside corner is where a stroke meets another's "
              "side (the H's bar, the n's arch leaving its stem, the K's "
              "crotch), in stems. 0 draws it sharp, as the reference "
              "typefaces draw it; the top is the roundest the reference "
              "typefaces draw their square joins.")

#: The range a shared knob (``axes.*``) moves in.  A value outside it leaves
#: the observed envelope and must be spelled ``beyond-observed(...)``.
AXIS_RANGE = (0.0, 1.0)

#: The blocks the randomize buttons move, besides the main knobs: the ones
#: that shape the letters.  Spacing, kerning and the tunables stay where they
#: are -- spacing's dials are bound to each other (a side's area must stay
#: under its depth), a tunable must land inside its measured envelope on every
#: glyph that declares it, so moving all of either at once is refused nearly
#: every time, and kerning does not show in the preview.
RANDOMIZED = ("weights", "metrics", "widths", "roles", "cap_roles", "counters")

#: How far "nudge" moves a dial: up to this fraction of its measured band
#: (of its slider, where it has no band) either way.
NUDGE = 0.15

#: Where "surprise" draws each main knob from.  The weight knob and
#: ``widths.scale`` are multipliers and an axis runs from 0 to 1, so each is
#: given as it is; the x-height as a share of the style's own.  Turned alone,
#: each knob draws all 71 letters, figures and ``&?!@()%$#`` across its whole
#: slider on every shipped style (renderer grotesque); turned together, the
#: corners of the whole sliders at weight 1.3, and the corners of these
#: spans, draw the @ and the s on every shipped style under its own renderer
#: (read 2026-12-09, since a folded rail is cut back to its envelope; they
#: refused an @ on demo-contrast and an s on humanist before).  A surprise
#: the engine refuses is eased back by the page.  The weight
#: is centred a little under the style's own so a press is as likely to be
#: bolder as lighter to the eye.  Each span is wide enough that a press
#: changes the colour, the width and the proportions at a glance.
SURPRISE_KNOBS = {
    WEIGHT: (0.6, 1.3),
    "widths.scale": (0.75, 1.25),
    "metrics.x_height": (0.8, 1.2),
    "axes.": (0.0, 1.0),
}

#: Where "surprise" draws a dial with a measured band: inside the band, and
#: within this share of the band's width either side of the style's own
#: value.  Across the whole band the engine refuses or misdraws letters on
#: one side or the other of several bands (an m refused once the shoulder
#: springs past about 0.72; an a refused at the bowl's lightest entry).
SURPRISE_BAND_REACH = 0.25

#: Where "surprise" draws a dial the ledger gives no band for: within this
#: share of its slider's span either side of the style's own value (about
#: 7 per cent of the value, for most).  Sliders of such dials reach 30 to 50
#: per cent either side of the style, far past where their letters still
#: look like each other.
SURPRISE_UNBANDED = 0.075

#: Dials "surprise" leaves where they are, because the engine draws broken
#: letters, without refusing them, close to the style's own value.  Put a
#: dial here when that is found, and take it off once the engine draws it
#: cleanly.  None is held now: the aperture and the bowl's attachment were,
#: until the engine stopped cutting the s and S terminals off and running
#: the stems of b, d, p and q past their line.
SURPRISE_HELD: frozenset[str] = frozenset()

#: The widths of single letters move together: one factor for all of them,
#: within :data:`SURPRISE_WIDTHS_TOGETHER` of the style's own width either
#: way, and each letter its own small difference on top, within
#: :data:`SURPRISE_WIDTHS_ALONE`.  Drawn one by one they come out a wide a
#: beside a pinched n, and the letters stop belonging to one typeface.
SURPRISE_WIDTHS_TOGETHER = 0.08
SURPRISE_WIDTHS_ALONE = 0.02

#: Family name of a downloaded font: the visitor's own build of a style.
#: ``{drawn}`` is empty for the style's own renderer, else the renderer's
#: name, capitalised, and a space: ``PheneType humanist Stencil Custom``.
FAMILY = "PheneType {style} {drawn}Custom"
#: File name of a downloaded font, on the same rule:
#: ``PheneType-humanist-stencil-custom.otf``.
FILE = "PheneType-{style}-{drawn}custom.otf"

#: What each renderer on the page's menu does, in plain words, and how much
#: longer than the standard ``grotesque`` it takes to build a whole font,
#: where that is worth saying (measured natively, ``neutral-grotesque``,
#: seed 0: grotesque 3.9 s, broadnib 2.0 s, stencil 4.0 s, handdrawn 5.1 s,
#: inline 7.0 s; ``serif-slab`` under serif about 1.2 times grotesque's).
#:
#: The two standard renderers each draw only the styles whose genome names
#: them: a serif typeface differs from a sans in its genome as much as in its
#: renderer, so ``serif`` on a sans style puts serifs on letters proportioned
#: for none, and ``grotesque`` on the slab draws its letters without the
#: slabs they are proportioned for.  ``monoline`` is registered but not
#: offered: it draws every stroke at one width straight on the skeleton, a
#: check of the skeleton, not a way to draw a typeface.  ``inline`` and
#: ``stencil`` cut into the grotesque letter whichever style they draw.
#:
#: ``builds_on`` names the renderer whose letter a renderer draws on (``None``
#: for one that draws its own strokes along the centrelines), and ``adds``
#: what a standard renderer draws beyond that letter.  Together they say what
#: a style loses under a showcase renderer: a style written for a renderer
#: that adds something, drawn by one that does not build on that renderer, is
#: drawn without it, and the page says so beside the drawing
#: (:func:`renderer_note`; the page draws what is selected or says why it
#: does not, rule 2026-12-07).
RENDERERS = {
    "grotesque": {
        "label": "grotesque (standard)",
        "doc": "The standard renderer for the sans styles: each stroke drawn "
               "at the weight the style gives it, thick and thin as the "
               "reference typefaces are.",
        "slower": None,
        "builds_on": None,
        "adds": None,
    },
    "serif": {
        "label": "serif (standard)",
        "doc": "The standard renderer for the serif styles: the strokes as "
               "the grotesque renderer draws them, with a serif at every end "
               "that calls for one.",
        "slower": None,
        "builds_on": "grotesque",
        "adds": "serifs",
    },
    "broadnib": {
        "label": "broadnib",
        "doc": "Written with a broad-edged pen held at one angle: thick where "
               "a stroke runs across the nib, hairline where it runs along "
               "it. The style's weights are not read.",
        "slower": None,
        "builds_on": None,
        "adds": None,
    },
    "handdrawn": {
        "label": "handdrawn",
        "doc": "Redrawn by a confident marker-pen hand: letters lean and "
               "bounce, strokes bow and the pen's width breathes.",
        "slower": None,
        "builds_on": None,
        "adds": None,
    },
    "inline": {
        "label": "inline",
        "doc": "The grotesque letter with a thin white line cut down the "
               "middle of every stroke.",
        "slower": "about twice as long",
        "builds_on": "grotesque",
        "adds": None,
    },
    "stencil": {
        "label": "stencil",
        "doc": "The grotesque letter with every closed counter cut open by "
               "narrow bridges, as a stencil needs.",
        "slower": None,
        "builds_on": "grotesque",
        "adds": None,
    },
}


# ---------------------------------------------------------------------------
# loading, cached
# ---------------------------------------------------------------------------

@lru_cache(maxsize=1)
def _corpus():
    return api.load_corpus()


@lru_cache(maxsize=None)
def _base(style: str):
    if style not in api.shipped_genomes():
        raise ValueError(f"no shipped style {style!r}; the styles are "
                         f"{list(api.shipped_genomes())}")
    return api.load_genome(style)


def _key(params) -> str:
    return json.dumps({str(k): float(v) for k, v in dict(params or {}).items()},
                      sort_keys=True)


@lru_cache(maxsize=None)
def _own(style: str, path: str) -> float:
    """The value the style itself states at ``path``."""
    return float(next(dial.value for dial
                      in api.describe_genome(_base(style), corpus=_corpus())
                      if dial.path == path))


@lru_cache(maxsize=8)
def _genome(style: str, key: str):
    params = json.loads(key)
    scale = params.pop(WEIGHT, None)
    if scale is not None:
        if not WEIGHT_RANGE[0] <= scale <= WEIGHT_RANGE[1]:
            raise ValueError(f"weight {scale:g} is outside "
                             f"{WEIGHT_RANGE[0]:g} to {WEIGHT_RANGE[1]:g}")
        for path in WEIGHT_DRIVES:
            params[path] = params.get(path, _own(style, path)) * scale
    corner = params.pop(corner_path(style), None)
    genome = _base(style).with_params(params) if params else _base(style)
    if corner is not None:
        genome = _with_corner(genome, float(corner))
    return genome


def corner_path(style: str) -> str:
    """The inside corner radius's path on ``style``: its value in the block
    of the renderer the style is written for."""
    return f"renderer_params.{own_renderer(style)}.{CORNER_KEY}"


def _with_corner(genome, radius: float):
    """``genome`` with the inside corner radius stated, in stems, in its own
    renderer's block -- set whether or not the genome states one, which
    ``Genome.with_params`` would refuse for a path the file does not
    have."""
    if not radius >= 0.0:
        raise ValueError(f"the inside corner radius must be 0 stems or more, "
                         f"not {radius:g}")
    params = dict(genome.renderer_params)
    params[genome.renderer] = {**(params.get(genome.renderer) or {}),
                               CORNER_KEY: radius}
    return dataclasses.replace(genome, renderer_params=params)


def _corner_own(style: str) -> float:
    """The inside corner radius ``style`` draws: its genome's, else the
    renderer's measured default."""
    from phene_type.render import grotesque             # internal: see above
    stated = (_base(style).renderer_params.get(own_renderer(style))
              or {}).get(CORNER_KEY)
    return float(grotesque.FILLET_STEMS if stated is None else stated)


@lru_cache(maxsize=1)
def _corner_top() -> float | None:
    """The top of the inside corner radius's slider: the top of the range the
    rule check holds a stated radius to
    (:func:`phene_type.schema.envelopes.inside_corner_range`, the median of
    the six square-tee rows' population maxima, 0.247 stems).  ``None``
    where the rows are not installed."""
    from phene_type.schema import envelopes            # internal: see above
    from phene_type.schema.evidence_check import load_wide
    try:
        span = envelopes.inside_corner_range(load_wide())
    except Exception:                                   # pragma: no cover
        return None
    return None if span is None else span[1]


def _corner_dial(style: str) -> dict | None:
    """The inside corner radius's slider on ``style``, or ``None`` where its
    renderer does not draw the grotesque letter or the rows are missing."""
    top = _corner_top()
    if own_renderer(style) not in CORNER_RENDERERS or top is None:
        return None
    value = _corner_own(style)
    step = _nice_step(top)
    places = _decimals(step)
    # the last step inside the range: the rule check refuses past its top
    high = round(math.floor(top / step + 1e-9) * step, places)
    return {"path": corner_path(style), "value": value,
            "min": min(0.0, value), "max": max(high, value), "step": step,
            "band": [0.0, top], "neutral": None, "geared": None,
            "doc": CORNER_DOC}


@lru_cache(maxsize=None)
def _glyph_names() -> dict[str, str]:
    """Character -> glyph name, from the corpus's own codepoints."""
    return {chr(character.codepoint): name
            for name, character in _corpus().characters.items()
            if character.codepoint is not None}


#: Rule-check outcome per (style, settings): ``None`` once the full rule set
#: has passed, else the message every glyph reports.
_checked: dict[tuple[str, str], str | None] = {}


# ---------------------------------------------------------------------------
# styles and dials
# ---------------------------------------------------------------------------

def styles() -> list[str]:
    """The shipped genome names, sorted."""
    return list(api.shipped_genomes())


def own_renderer(style: str) -> str:
    """The standard renderer ``style`` is written for: the one its genome
    names, and the one the page draws it with until a showcase renderer is
    picked."""
    return _base(style).renderer


def _renderer(style: str, renderer: str | None) -> str:
    """The renderer that draws ``style``: its own when ``renderer`` is
    ``None``.  A standard renderer other than the style's own is a
    ``ValueError``; it draws only the styles written for it."""
    own = own_renderer(style)
    if renderer is None or renderer == own:
        return own
    if (renderer in RENDERERS
            and api.renderers.describe(renderer).tier == "standard"):
        raise ValueError(f"{style} is drawn by {own}; {renderer} draws only "
                         "the styles written for it")
    return renderer


def renderer_note(style: str, renderer: str | None) -> str | None:
    """What the page says beside a drawing of ``style`` by ``renderer``, or
    ``None`` when the drawing is what is selected.

    A style written for a renderer that adds something to the letter it
    builds on (``serif`` adds serifs to the grotesque letter), drawn by a
    showcase renderer that does not build on the style's own, is drawn
    without that addition: ``stencil`` and ``inline`` cut into the grotesque
    letter, ``broadnib`` and ``handdrawn`` draw their own strokes along the
    centrelines.  Derived from the genome's renderer and :data:`RENDERERS`,
    never from a style's name.
    """
    own = own_renderer(style)
    renderer = renderer or own
    if renderer == own or renderer not in RENDERERS:
        return None
    adds = RENDERERS[own]["adds"]
    if not adds or RENDERERS[renderer]["builds_on"] == own:
        return None
    base = RENDERERS[renderer]["builds_on"]
    how = (f"cuts into the {base} letter" if base else
           "draws its own strokes along the letters' centrelines")
    return (f"The {renderer} renderer {how}, so {style}'s {adds} are not "
            f"drawn. {own.capitalize()}, the renderer {style} is written "
            f"for, draws them.")


def corner_note(style: str, renderer: str | None, params) -> str | None:
    """What the page says when the inside corner radius is moved and the
    renderer drawing ``style`` does not read it: a showcase renderer draws
    its own corners (``stencil`` and ``inline`` the grotesque letter's
    measured default, ``broadnib`` and ``handdrawn`` their own strokes).
    ``None`` when the dial is at the style's own value or the drawing reads
    it."""
    own = own_renderer(style)
    renderer = renderer or own
    path = corner_path(style)
    moved = path in dict(params or {}) and abs(
        float(dict(params)[path]) - _corner_own(style)) > 1e-9
    if not moved or renderer == own:
        return None
    return (f"The {renderer} renderer does not read the inside corner "
            f"radius, so it is not drawn. {own.capitalize()}, the renderer "
            f"{style} is written for, draws it.")


def _nice_step(span: float) -> float:
    """A round step giving a slider of a few hundred positions over ``span``."""
    if span <= 0:
        return 0.001
    raw = span / 300.0
    power = 10.0 ** math.floor(math.log10(raw))
    for factor in (1.0, 2.0, 5.0, 10.0):
        if raw <= factor * power:
            return factor * power
    return 10.0 * power                                   # pragma: no cover


def _decimals(step: float) -> int:
    return max(0, -math.floor(math.log10(step) + 1e-9))


def _fallback_range(path: str, value: float) -> tuple[float, float]:
    """A slider range for a dial the ledger gives no population range for."""
    if path.startswith("axes."):
        return AXIS_RANGE
    if path == "widths.scale":
        return (0.7, 1.3)
    if path == "weights.contrast":
        return (0.2, 1.0)
    if path in ("weights.stem", "weights.cap_stem"):
        return (value * 0.4, value * 2.2)
    if value == 0.0:
        return (-30.0, 30.0) if path.endswith("angle") else (-0.5, 0.5)
    low, high = sorted((value * 0.5, value * 1.5))
    if path.startswith(("metrics.", "widths.", "spacing.")):
        low, high = sorted((value * 0.7, value * 1.3))
    return (low, high)


def _geared(kind: str) -> str | None:
    """What moves a dial besides its own slider: the axis that gears it, or
    ``"weight"`` for a width stated in stems, which follows the stem weight
    (and so the page's own weight knob)."""
    if kind.startswith("axis:"):
        return kind.split(":", 1)[1]
    return "weight" if kind == "stems" else None


# ---------------------------------------------------------------------------
# where a style can be drawn: each slider's per-style limits
# ---------------------------------------------------------------------------
#
# A setting that cannot be drawn is not offered silently (rule, 2026-12-07).
# Six kinds of dial have ends the style cannot draw, and for each the page
# reads the limit from the check or the construction that refuses it, never
# from a table of its own: a tunable from the rule check's own envelopes, a
# spacing dial from the spacing solver's own condition, the arch's two
# heights from the arch construction's own order, the ascender, under a
# renderer that draws head serifs, from that renderer's own reading of
# where a head serif's wing is lost (:func:`_head_limits`), and the
# openness, under a renderer that draws balls at a mouth, from its reading
# of where a ball closes on its bowl (:func:`_ball_limits`), and a tunable
# placing the end of a straight stroke from the stroke's own description:
# the end stays on its side of a node the stroke passes through at a stated
# height (:func:`_through_limits`).  Each limit is read at the
# style's own settings: one dial moved alone always draws, and a combination
# a limit does not cover is refused in plain words when drawn (:func:`_plain`).

#: What the page says beside a slider its style's limit has narrowed.
LIMIT_TUNABLE = ("This range is what the reference typefaces cover for every "
                 "letter this dial shapes; outside it the style's rules "
                 "refuse the drawing.")
LIMIT_TUNABLE_BEYOND = ("This style sets this dial past what the reference "
                        "typefaces cover, so the slider stays on that side of "
                        "their range.")
LIMIT_SPACING = ("This range stops where a letter's side could no longer hold "
                 "the space asked for, with this style's other spacing "
                 "settings.")
LIMIT_ARCH_TURN = ("This range stops where an arch could no longer be drawn "
                   "with this style's other settings: an arch turns straight "
                   "below its top, and above the point where a second arch "
                   "branches from it.")
LIMIT_ARCH_BRANCH = ("This range stops where a second arch would branch above "
                     "the point where the first arch turns straight, at this "
                     "style's other settings.")


LIMIT_ASCENDER_HEAD = ("This range stops where the serif on top of a tall "
                       "letter would start to run into the round part below "
                       "it and be cut short, at this style's other settings.")


LIMIT_OPENNESS_BALL = ("This range stops where the round end of a letter's "
                       "hook would close against the letter's own bowl, at "
                       "this style's other settings.")


LIMIT_THROUGH = ("This range stops where the end of a stroke would pass the "
                 "point where another stroke crosses it, which the letter "
                 "cannot draw.")


class _Limit(NamedTuple):
    """Where one dial can be drawn on a style: ``low`` and ``high`` (``None``
    where that side is free), whether the dial may sit on each of them
    (``closed``, low then high), and what the page says when they narrow its
    slider."""

    low: float | None
    high: float | None
    closed: tuple[bool, bool]
    why: str


@lru_cache(maxsize=None)
def _limits(style: str) -> dict[str, _Limit]:
    """Every per-style limit of ``style``'s dials, by path."""
    out = {**_tunable_limits(style), **_spacing_limits(style),
           **_arch_limits(style), **_head_limits(style),
           **_ball_limits(style)}
    for path, through in _through_limits(style).items():
        out[path] = _narrowed(out.get(path), through)
    return out


def _narrowed(limit: "_Limit | None", inner: "_Limit") -> "_Limit":
    """``limit`` cut to ``inner`` on each side ``inner`` is the tighter, the
    side's own closure and words taken with it."""
    if limit is None:
        return inner
    low, high = limit.low, limit.high
    closed, why = list(limit.closed), limit.why
    if inner.low is not None and (low is None or inner.low > low):
        low, closed[0], why = inner.low, inner.closed[0], inner.why
    if inner.high is not None and (high is None or inner.high < high):
        high, closed[1], why = inner.high, inner.closed[1], inner.why
    return _Limit(low, high, (closed[0], closed[1]), why)


def _through_limits(style: str) -> dict[str, _Limit]:
    """A straight stroke whose end a tunable places (``axis(dof(...))``)
    cannot end past a node it passes through at a stated height: the node
    is placed ``on()`` the stroke, and the stroke no longer reaches it (the
    f's turn below its bar, ``f/nodes/cross/at/h: on(stem) has no
    solution``).  The end may stand level with that node and no further,
    on the side it stands at the style's own settings.  Read from every
    alternate's description, the tunable's neutral and the style's own
    delta."""
    genome = _base(style)
    out: dict[str, list] = {}
    for character in _corpus().characters.values():
        for alternate in character.alternates.values():
            for edge in alternate.edges.values():
                if edge.form != "line" or not edge.through:
                    continue
                for end_id in (edge.from_node, edge.to_node):
                    end = alternate.nodes.get(end_id)
                    at = end.at_v if end is not None else None
                    if (at is None or at.kind != "tunable" or at.domain != "axis"
                            or not at.source.startswith("axis(")):
                        continue
                    feature, neutral = at.form.name, float(at.form.default)
                    setting = genome.tunables.get(feature)
                    own = neutral + (setting.delta if setting is not None else 0.0)
                    for ref in edge.through:
                        mid = alternate.nodes.get(getattr(ref, "node", None))
                        fixed = mid.at_v if mid is not None else None
                        if fixed is None or fixed.number is None:
                            continue
                        bound = float(fixed.number) - neutral
                        side = out.setdefault(f"tunables.{feature}", [None, None])
                        if own > float(fixed.number):
                            side[0] = bound if side[0] is None else max(side[0], bound)
                        elif own < float(fixed.number):
                            side[1] = bound if side[1] is None else min(side[1], bound)
    return {path: _Limit(low, high, (True, True), LIMIT_THROUGH)
            for path, (low, high) in out.items()}


def _tunable_limits(style: str) -> dict[str, _Limit]:
    """Each tunable's deltas the rule check passes, its marker kept: the
    intersection of its declarers' envelopes, or for a ``beyond-observed``
    one the side of it the style's own delta stands on
    (:func:`phene_type.schema.envelopes.admissible_deltas`, which reads the
    envelopes the check refuses against)."""
    from phene_type.schema import envelopes            # internal: see above
    from phene_type.schema.evidence_check import load_wide
    try:
        wide = load_wide()
    except Exception:                                   # pragma: no cover
        return {}            # no envelopes: the check skips them, and so do we
    out = {}
    found_all = envelopes.admissible_deltas(_corpus(), _base(style), wide)
    for feature, found in found_all.items():
        if found is None:
            continue
        out[f"tunables.{feature}"] = _Limit(
            found.low, found.high, (found.closed, found.closed),
            LIMIT_TUNABLE if found.closed else LIMIT_TUNABLE_BEYOND)
    return out


def _spacing_limits(style: str) -> dict[str, _Limit]:
    """The spacing dials' limits from the solver's own condition: a side
    solves only while ``area x multiplier < depth x |band|`` for every
    multiplier the table gives a side, the spanning one among them
    (:meth:`phene_type.spacing.sidebearings.SpacingPolicy.solvable`,
    :func:`~phene_type.spacing.sidebearings.solve_sidebearing`).  Each dial
    is limited with the style's other spacing settings held."""
    from phene_type.spacing import sidebearings        # internal: see above
    genome = _base(style)
    policy = sidebearings.SpacingPolicy.from_genome(genome)
    ceiling = policy.depth * policy.band_height
    factors = [policy.factor(side, vertical)
               for vertical in sidebearings.VERTICAL_FRAMES
               for side in sidebearings.SIDE_CLASSES]
    if policy.spanning is not None:
        factors.append(policy.spanning)
    out = {"spacing.area": _Limit(None, ceiling / max(factors),
                                  (False, False), LIMIT_SPACING),
           "spacing.depth": _Limit(policy.area * max(factors)
                                   / policy.band_height, None, (False, False),
                                   LIMIT_SPACING),
           "spacing.spanning": _Limit(None, ceiling / policy.area,
                                      (False, False), LIMIT_SPACING)}
    for key in sidebearings.TABLE_KEYS:
        out[f"spacing.{key}"] = _Limit(None, ceiling / policy.area,
                                       (False, False), LIMIT_SPACING)
    return out


@lru_cache(maxsize=None)
def _arch_glyphs() -> tuple[str, ...]:
    """The characters some form of which draws an arch."""
    return tuple(sorted(
        name for name, character in _corpus().characters.items()
        if any(edge.form == "arch" for alternate in character.alternates.values()
               for edge in alternate.edges.values())))


def _arch_limits(style: str) -> dict[str, _Limit]:
    """The arch's two heights, from the arch construction's own order.

    An arch whose far end is free turns straight at the blend height,
    ``roles.shoulder.descent`` of its frame from the line opposite its crown,
    and the construction refuses a blend at or past the crown
    (:func:`phene_type.resolver.curves.construct_arch`), a node attached
    to the arch before the blend, where only the straight run takes one
    (``_project_attachments``), and a blend within
    :data:`~phene_type.resolver.curves.ARCH_QUADRANT_FLOOR` font units of the
    crown, where the far quadrant is too short to draw.  The crown and the
    attached nodes are read from the style's own arches as drawn, each as a
    share of its frame from that line: the descent stays at or above every
    attached node and that floor below every crown.  The node a second arch branches from stands at
    ``roles.shoulder.spring`` (the same share, read from the same line), so
    the springing stays at or below the style's own descent.
    """
    from phene_type.resolver import curves             # internal: see above
    genome = _base(style)
    shoulder = genome.roles.get("shoulder") or {}
    if "descent" not in shoulder or not _arch_glyphs():
        return {}
    resolved = api.resolve(_corpus(), genome, seed=genome.seed,
                           validate="none", glyphs=list(_arch_glyphs()))
    crowns, attached = [], []
    for name, glyph in resolved.glyphs.items():
        span = (glyph.frame.cap_height if _corpus().characters[name].vertical
                == "cap" else glyph.frame.x_height)
        edges: dict[str, list] = {}
        for segment in glyph.segments:
            if segment.form == "arch":
                edges.setdefault(segment.parent_edge, []).append(segment)
        for segments in edges.values():
            last = segments[-1]
            if not any(t.segment == last.id and t.which_end == "end"
                       for t in glyph.terminals):
                continue          # ends on a joint: no blend, no descent
            start = segments[0].centerline[0][0]
            end = last.centerline[-1][-1]
            up = end[1] < start[1]      # via up: the arch falls to its end

            def share(y, up=up):
                return ((y - glyph.frame.baseline) if up else
                        (glyph.frame.baseline + span - y)) / span

            ys = [p[1] for s in segments for cubic in s.centerline for p in cubic]
            # the blend stays the far quadrant's least height below the crown
            crowns.append(share(max(ys) if up else min(ys))
                          - curves.ARCH_QUADRANT_FLOOR / span)
            attached += [share(s.centerline[-1][-1][1]) for s in segments[:-1]]
    if not crowns:
        return {}
    out = {"roles.shoulder.descent": _Limit(
        max(attached) if attached else None, min(crowns), (True, False),
        LIMIT_ARCH_TURN)}
    if attached and "spring" in shoulder:
        out["roles.shoulder.spring"] = _Limit(
            None, float(shoulder["descent"]), (True, True), LIMIT_ARCH_BRANCH)
    return out


def _head_limits(style: str) -> dict[str, _Limit]:
    """The ascender's floor where the style's renderer reads one: the
    lowest ascender at which every head serif standing on it keeps the
    wings it draws at the style's own settings
    (:func:`phene_type.render.serif.ascender_floor`, the renderer's own
    arriving-rail cut).  Read over the style's letters and figures as
    drawn at its own settings, from the renderer the genome names; a
    renderer that reads none limits nothing."""
    import sys as _sys
    from phene_type.build.driver import inject_renderer_params  # internal
    from phene_type.render import base as render_base          # internal
    genome = _base(style)
    engine = render_base.get(genome.renderer)
    floor_of = getattr(_sys.modules[engine.__module__], "ascender_floor", None)
    if floor_of is None:
        return {}
    floors = [floor for floor in (
        floor_of(inject_renderer_params(glyph, genome, genome.renderer))
        for glyph in _own_resolved(style).values()) if floor is not None]
    if not floors:
        return {}
    return {"metrics.ascender": _Limit(max(floors), None, (False, False),
                                       LIMIT_ASCENDER_HEAD)}


#: The aperture lever's dial, which narrows or widens every mouth.
OPENNESS = "roles.aperture.openness"
#: Halvings of the openness range a ball's floor is searched in: the dial's
#: own value over 2**10 is about a thousandth, under the slider's step.
_BALL_HALVINGS = 10


def _renderer_reading(genome, name: str):
    """A reading the renderer the genome names exports by ``name``, or
    ``None`` where it exports none."""
    import sys as _sys
    from phene_type.render import base as render_base          # internal
    engine = render_base.get(genome.renderer)
    return getattr(_sys.modules[engine.__module__], name, None)


def _ball_limits(style: str) -> dict[str, _Limit]:
    """The openness dial's floor where the style's renderer draws balls at
    an aperture's mouth: the lowest openness at which every such ball stays
    a counter-raster pixel clear of its letter's other strokes
    (:func:`phene_type.render.serif.ball_clearance`, geometry only, no
    outline drawn).  Searched by halving between nothing and the style's own
    openness over the glyphs that draw such a ball at the style's own
    settings, resolving only those; a renderer that reads no clearance, or
    a style that draws no such ball, limits nothing."""
    from phene_type.build.driver import inject_renderer_params  # internal
    genome = _base(style)
    clearance = _renderer_reading(genome, "ball_clearance")
    if clearance is None or OPENNESS not in {
            d.path for d in api.describe_genome(genome, corpus=_corpus())}:
        return {}
    own = _own(style, OPENNESS)

    def clear(candidate, names) -> dict[str, float | None]:
        resolved = api.resolve(_corpus(), candidate, seed=candidate.seed,
                               validate="none", glyphs=list(names))
        return {name: clearance(inject_renderer_params(
            glyph, candidate, candidate.renderer))
            for name, glyph in resolved.glyphs.items()}

    names = [name for name, glyph in _own_resolved(style).items()
             if clearance(inject_renderer_params(
                 glyph, genome, genome.renderer)) is not None]
    if not names:
        return {}

    def opens(value: float) -> bool:
        try:
            readings = clear(genome.with_params({OPENNESS: value}), names)
        except Exception:                               # the lever refuses
            return False
        return all(reading is not None and reading >= 0.0
                   for reading in readings.values())

    low, high = 0.0, own
    if opens(low):
        return {}
    for _ in range(_BALL_HALVINGS):
        middle = 0.5 * (low + high)
        if opens(middle):
            high = middle
        else:
            low = middle
    return {OPENNESS: _Limit(high, None, (True, False), LIMIT_OPENNESS_BALL)}


@lru_cache(maxsize=None)
def _own_resolved(style: str) -> dict:
    """The style's letters and figures resolved at its own settings, read
    once for every limit that reads them (:func:`_head_limits`,
    :func:`_ball_limits`)."""
    genome = _base(style)
    names = sorted(name for name, character in _corpus().characters.items()
                   if character.codepoint is not None
                   and chr(character.codepoint).isascii()
                   and chr(character.codepoint).isalnum())
    return dict(api.resolve(_corpus(), genome, seed=genome.seed,
                            validate="none", glyphs=names).glyphs)


def _inward(limit: _Limit | None, low: float, high: float, step: float,
            places: int) -> tuple[float, float]:
    """The slider ends ``low``..``high`` (multiples of ``step``) moved in to
    the nearest multiples ``limit`` admits."""
    if limit is None:
        return low, high
    if limit.low is not None:
        first = math.ceil(limit.low / step - 1e-9)
        if not limit.closed[0] and first * step <= limit.low + 1e-9:
            first += 1
        low = max(low, round(first * step, places))
    if limit.high is not None:
        last = math.floor(limit.high / step + 1e-9)
        if not limit.closed[1] and last * step >= limit.high - 1e-9:
            last -= 1
        high = min(high, round(last * step, places))
    return low, high


def _dial(dial, axes, limit: _Limit | None = None) -> dict:
    value = float(dial.value)
    band = None
    if dial.low is not None and dial.high is not None:
        band = [float(dial.low), float(dial.high)]
    neutral = None if dial.neutral is None else float(dial.neutral)
    if band is not None and dial.kind == "tunables":
        # A tunable's value is a delta and its band is on neutral + delta.
        low, high = ((band[0] - neutral, band[1] - neutral)
                     if neutral is not None else _fallback_range(dial.path, value))
    elif band is not None:
        low, high = band
    else:
        low, high = _fallback_range(dial.path, value)
    stated = SLIDERS.get(dial.path, {})
    if "range" in stated:
        low, high = stated["range"]
    low, high = min(low, value), max(high, value)
    step = _nice_step(high - low)
    places = _decimals(step)
    lowest, highest = _inward(limit,
                              round(math.floor(low / step) * step, places),
                              round(math.ceil(high / step) * step, places),
                              step, places)
    out = {
        "path": dial.path,
        "value": value,
        "min": min(lowest, value),
        "max": max(highest, value),
        "step": step,
        "band": band,
        "neutral": neutral,
        "geared": _geared(dial.kind),
    }
    if dial.path.startswith("axes."):
        axis = axes[dial.path.split(".", 1)[1]]
        out["doc"] = axis.doc
        out["drives"] = sorted(axis.drives)
    elif "doc" in stated:
        out["doc"] = stated["doc"]
    if limit is not None and (
            (limit.low is not None and limit.low > low + step / 2)
            or (limit.high is not None and limit.high < high - step / 2)):
        out["limit"] = limit.why
    return out


def describe(style: str) -> dict:
    """The knobs of one style.

    ``knobs`` holds the main ones: the style's shared axes (only a genome that
    states one has it), then the page's own weight knob (:data:`WEIGHT`, a
    multiplier on both stem weights), ``widths.scale`` and the x-height.
    ``groups`` holds every other numeric dial, the two stem weights among
    them, grouped by the genome block it lives in.  Each dial carries its ``value``, a slider
    ``min``/``max``/``step``, ``band`` -- the ledger's population range where
    it gives one, else ``None`` -- and ``geared``, the axis that moves it when
    one does.  A tunable's value, band and slider are all in the genome's own
    terms: the slider moves the delta, and ``band`` is on ``neutral + delta``.
    A slider runs only where the style can be drawn with that dial moved
    alone (:func:`_limits`), and a dial whose slider that narrows carries
    ``limit``, what the page says about it in plain words.
    ``notes`` maps each renderer the page offers this style to what the page
    says beside its drawing, or ``None`` (:func:`renderer_note`).
    A style written for a renderer that draws the grotesque letter has the
    inside corner radius in a group of its own, ``corners``, from 0 to the
    population's top (:func:`_corner_dial`), whether or not its genome
    states one.
    """
    genome = _base(style)
    axes = api.load_axes()
    limits = _limits(style)
    dials = {}
    corner = _corner_dial(style)
    for dial in api.describe_genome(genome, corpus=_corpus()):
        if dial.path in NOT_DIALS:
            continue
        if isinstance(dial.value, bool) or not isinstance(dial.value, (int, float)):
            continue
        if corner is not None and dial.path == corner["path"]:
            continue                      # stated: the slider below shows it
        dials[dial.path] = _dial(dial, axes, limits.get(dial.path))
    if corner is not None:
        dials[corner["path"]] = corner
    dials[WEIGHT] = {
        "path": WEIGHT, "value": 1.0, "min": WEIGHT_RANGE[0],
        "max": WEIGHT_RANGE[1], "step": 0.01, "band": None, "neutral": None,
        "geared": None, "drives": list(WEIGHT_DRIVES),
        "doc": "One weight for the whole font: multiplies both stem weights, "
               "keeping the ratio the style chose.",
    }
    main = [path for path in dials if path.startswith("axes.")]
    main += [WEIGHT] + [path for path in MAIN_DIALS if path in dials]
    def block_of(path: str) -> str:
        if corner is not None and path == corner["path"]:
            return "corners"
        return path.split(".", 1)[0]

    groups = []
    for block, label in GROUPS:
        members = [dials[path] for path in dials
                   if block_of(path) == block and path not in main]
        if members:
            groups.append({"kind": block, "label": label, "dials": members})
    listed = {d["path"] for g in groups for d in g["dials"]} | set(main)
    rest = [dials[path] for path in dials if path not in listed]
    if rest:
        groups.append({"kind": "other", "label": "Other", "dials": rest})
    offered = [genome.renderer] + [
        name for name in RENDERERS
        if api.renderers.describe(name).tier == "showcase"]
    return {
        "style": style,
        "renderer": genome.renderer,
        "notes": {name: renderer_note(style, name) for name in offered},
        "seed": genome.seed,
        "version": api.__version__,
        "knobs": [dials[path] for path in main],
        "groups": groups,
    }


# ---------------------------------------------------------------------------
# randomizing
# ---------------------------------------------------------------------------

def _uniform(seed, path: str) -> float:
    """A number in [0, 1) fixed by the seed and the dial, from a hash."""
    digest = hashlib.sha256(f"{seed}|{path}".encode()).digest()
    return int.from_bytes(digest[:8], "big") / 2.0 ** 64


def _band(dial: dict) -> tuple[float, float] | None:
    """A dial's measured band in its slider's own terms."""
    if not dial["band"]:
        return None
    low, high = dial["band"]
    if dial["path"].startswith("tunables.") and dial["neutral"] is not None:
        low, high = low - dial["neutral"], high - dial["neutral"]
    return low, high


def _on_grid(value: float, low: float, high: float, step: float) -> float:
    """``value`` moved to the nearest multiple of ``step`` between ``low``
    and ``high`` -- a position the dial's slider can show.  Its range starts
    on a multiple of the step, so the slider's positions are exactly those
    multiples.  Should no multiple lie between the two, the nearest one."""
    places = _decimals(step)
    first, last = math.ceil(low / step - 1e-9), math.floor(high / step + 1e-9)
    index = round(value / step)
    if first <= last:
        index = min(max(index, first), last)
    return round(index * step, places)


def _surprise_span(dial: dict) -> tuple[float, float]:
    """Where "surprise" draws ``dial`` from, before :func:`_on_grid`: see
    :data:`SURPRISE_KNOBS`, :data:`SURPRISE_UNBANDED` and the band."""
    path, value = dial["path"], dial["value"]
    knob = SURPRISE_KNOBS.get("axes." if path.startswith("axes.") else path)
    band = _band(dial)
    if path == "metrics.x_height":
        low, high = value * knob[0], value * knob[1]
    elif knob is not None:
        low, high = knob
    elif band:
        reach = SURPRISE_BAND_REACH * (band[1] - band[0])
        low, high = max(band[0], value - reach), min(band[1], value + reach)
        if low > high:              # the style itself sits outside its band
            low = high = value
    else:
        reach = SURPRISE_UNBANDED * (dial["max"] - dial["min"])
        low, high = value - reach, value + reach
    return max(low, dial["min"]), min(high, dial["max"])


def _together(path: str) -> bool:
    """A width of single letters (or of a class of capitals), which surprise
    moves with the others: every width but ``widths.scale``."""
    return path.startswith("widths.") and path != "widths.scale"


def _surprise_target(dial: dict, seed) -> float:
    """The value a full-strength surprise gives ``dial``, before
    :func:`_on_grid`."""
    path, value = dial["path"], dial["value"]
    if _together(path) and not _band(dial):
        shared = 2.0 * _uniform(seed, "widths, together") - 1.0
        alone = 2.0 * _uniform(seed, path) - 1.0
        target = value * (1.0 + SURPRISE_WIDTHS_TOGETHER * shared
                          + SURPRISE_WIDTHS_ALONE * alone)
        return min(max(target, dial["min"]), dial["max"])
    low, high = _surprise_span(dial)
    return low + _uniform(seed, path) * (high - low)


def _toward(own: float, target: float, strength: float, low: float,
            high: float, step: float) -> float:
    """``strength`` of the way from ``own`` to ``target``, on the slider's
    step grid between ``low`` and ``high``.  A position that rounds past
    ``own`` -- the wrong side of the style's own value -- is ``own`` itself,
    so a smaller strength never lands further from the style."""
    if strength <= 0.0:
        return own
    value = _on_grid(own + strength * (target - own), low, high, step)
    if (value - own) * (target - own) < 0:
        return own
    return value


def randomize(style: str, params, how: str, seed, strength: float = 1.0) -> dict:
    """New settings for many dials at once: ``params`` with the randomized
    dials replaced.

    ``how`` is ``"nudge"`` -- each dial moves at most :data:`NUDGE` of its
    measured band from where it is now, and stays inside the band where it
    has one (or between the band and its current value, if it is already
    outside) -- or ``"surprise"``, a new typeface drawn around the style:

    * the main knobs anywhere in :data:`SURPRISE_KNOBS`, spans measured
      across the shipped styles to keep nearly every glyph drawable;
    * every other dial with a measured band inside the band, near the
      style's own value (:data:`SURPRISE_BAND_REACH`);
    * the widths of single letters by one shared factor and a small
      difference each (:data:`SURPRISE_WIDTHS_TOGETHER`,
      :data:`SURPRISE_WIDTHS_ALONE`), so the letters stay related;
    * any other dial within :data:`SURPRISE_UNBANDED` of its slider either
      side of the style's own value;
    * none of :data:`SURPRISE_HELD`, which keep the value ``params`` gives.

    ``seed`` fixes the draw: the same seed gives the same settings.
    ``strength``, from 0 to 1, is how far a surprise goes from the style's own
    value toward that draw: 0.5 is half way, and 0 is the style itself (with
    the dials a surprise leaves alone as ``params`` gives them).  The page
    asks again at a smaller strength, with the same seed, when the engine
    refuses a glyph.  A nudge reads it as the share of its move it makes.
    Every value returned is a position on the dial's slider: a multiple of
    its ``step``.

    A dial typed in beyond its slider's range is treated as one outside its
    band: a nudge leaves it where it is or brings it back toward the slider,
    never further than :data:`NUDGE` of the band and never further out.  A
    surprise starts from the style, so it puts it back on the slider.

    The dials moved are the main knobs and every dial in :data:`RANDOMIZED`,
    except those something else drives, which are treated as the page treats
    them: a dial an axis gears, or a width stated in stems, is left to follow
    its axis or the stem weight (a hand-set value there is dropped, so it
    follows again), and the two stem weights are left to the page's own
    weight knob, which is randomized in their place.  Other dials keep the
    value ``params`` gives them.  A value that comes to the style's own is
    left out, as the page leaves out a slider moved back to it.  A path the
    style has no dial for is dropped: it can only be left over from another
    style, and every glyph would be refused with it.
    """
    if how not in ("nudge", "surprise"):
        raise ValueError(f"how must be 'nudge' or 'surprise', not {how!r}")
    strength = float(strength)
    if not 0.0 <= strength <= 1.0:
        raise ValueError(f"strength must be from 0 to 1, not {strength:g}")
    info = describe(style)
    dials = info["knobs"] + [d for g in info["groups"] for d in g["dials"]]
    known = {dial["path"] for dial in dials}
    current = {str(k): float(v) for k, v in dict(params or {}).items()
               if str(k) in known}
    driven = set(WEIGHT_DRIVES)
    knobs = {dial["path"] for dial in info["knobs"]}
    out = dict(current)
    for dial in dials:
        path = dial["path"]
        if dial["geared"] or path in driven:
            out.pop(path, None)
            continue
        if path not in knobs and path.split(".", 1)[0] not in RANDOMIZED:
            continue
        if how == "surprise" and path in SURPRISE_HELD:
            continue
        low, high, step = dial["min"], dial["max"], dial["step"]
        now = current.get(path, dial["value"])
        if how == "nudge":
            unit = 2.0 * _uniform(seed, path) - 1.0       # in [-1, 1)
            band = _band(dial)
            reach = NUDGE * ((band[1] - band[0]) if band else (high - low))
            if band:
                low, high = max(low, band[0]), min(high, band[1])
            low, high = min(low, now), max(high, now)
            low, high = max(low, now - reach), min(high, now + reach)
            value = min(max(now + strength * unit * reach, low), high)
            value = _on_grid(value, low, high, step)
        else:
            value = _toward(dial["value"], _surprise_target(dial, seed),
                            strength, low, high, step)
        if abs(value - dial["value"]) < step / 2:
            out.pop(path, None)
        else:
            out[path] = value
    return out


# ---------------------------------------------------------------------------
# renderers and their options
# ---------------------------------------------------------------------------

def _range(key, label, value, low, high, step, unit, doc, scale=None) -> dict:
    return {"key": key, "label": label, "kind": "range", "value": float(value),
            "min": float(low), "max": float(high), "step": step, "unit": unit,
            "doc": doc, "scale": scale}


@lru_cache(maxsize=1)
def _option_table() -> dict[str, tuple[dict, ...]]:
    """Each offered renderer's options, as the page shows them.

    The defaults, the lower limits and the choices are the renderer modules'
    own, read from them (they are not public names, which is why they are
    imported here and nowhere else).  The top of each slider is the page's:
    the engine sets none for most options, so each stops where the shipped
    styles still draw, or a little past where glyphs begin to be refused
    (the inline line from about 0.35, measured on ``neutral-grotesque``,
    seed 0), so the visitor can see the edge as the weight knob shows it.

    A broad nib is sized in font units by the engine, with defaults that scale
    from the lowercase stem; here it is sized in stems (``"scale": "stem"``)
    and multiplied by the stem weight of the settings being drawn, so the pen
    follows the weight knob as the engine's own default does.
    """
    from phene_type.render import broadnib, handdrawn, inline, stencil
    return {
        "grotesque": (),
        "serif": (),
        "broadnib": (
            _range("nib_width", "Nib width", broadnib.NIB_WIDTH_STEMS,
                   0.25, 2.0, 0.01, "stems",
                   "How long the pen's edge is: the weight of a stroke drawn "
                   "across it.", scale="stem"),
            _range("nib_thickness", "Nib thickness",
                   broadnib.NIB_THICKNESS_STEMS, 0.02, 0.6, 0.01, "stems",
                   "How thick the pen is: the weight of a hairline.",
                   scale="stem"),
            _range("nib_angle", "Nib angle", broadnib.NIB_ANGLE, -90, 90, 1,
                   "degrees", "The angle the pen is held at."),
        ),
        "handdrawn": (
            _range("wobble", "Wobble", handdrawn.DEFAULT_WOBBLE, 0, 1, 0.01, "",
                   "How unsteady the hand is; 0 draws the plain skeleton "
                   "with round ends."),
            {"key": "seed", "label": "Hand", "kind": "seed", "value": 0,
             "min": handdrawn.SEED_RANGE[0], "max": handdrawn.SEED_RANGE[1],
             "step": 1, "unit": "",
             "doc": "Each whole number is a different hand."},
        ),
        "inline": (
            _range("inline_width", "Line width", inline.INLINE_WIDTH,
                   0, 0.4, 0.01, "of the stroke",
                   "The white line's width as a share of the stroke's "
                   "weight; 0 draws no line."),
            _range("end_gap", "Gap at an end", inline.END_GAP, 0, 2.5, 0.01,
                   "stroke weights",
                   "How far the line stops short of a stroke's free end."),
            _range("min_weight", "Lightest stroke lined", inline.MIN_WEIGHT,
                   0, 1.5, 0.01, "stems",
                   "A stroke lighter than this anywhere stays solid."),
            _range("min_span", "Shortest line", inline.MIN_SPAN, 0, 3, 0.01,
                   "stems",
                   "A stroke whose line would be shorter than this stays "
                   "solid."),
        ),
        "stencil": (
            _range("bridge", "Bridge width", stencil.BRIDGE_STEMS,
                   stencil.BRIDGE_MIN_STEMS, 1.5, 0.01, "stems",
                   "How wide each cut is."),
            {"key": "bridges", "label": "Bridges", "kind": "choice",
             "value": stencil.BRIDGES[0], "unit": "",
             "choices": [[name, {"both": "top and bottom"}.get(name, name + " only")]
                         for name in stencil.BRIDGES],
             "doc": "Which walls of each counter are cut."},
        ),
    }


def renderers() -> list[dict]:
    """The renderers the page offers: the standard ones the styles name, then
    every showcase one.

    A standard renderer is offered for the styles written for it alone
    (:func:`own_renderer`), and only when one of :func:`styles` names it; a
    showcase renderer is offered for every style.  Each has its ``name``, a
    menu ``label``, its ``tier`` (``"standard"`` or ``"showcase"``, as the
    engine declares it), ``doc`` (what it does, in plain words), ``slower``
    (how much longer than ``grotesque`` a whole font takes, or ``None``) and
    ``options``: one entry per option, with
    ``key``, ``label``, ``kind`` (``"range"``, ``"choice"`` or ``"seed"``),
    the default ``value``, ``doc`` and ``unit``; a range has ``min``,
    ``max`` and ``step``, a seed its whole-number ``min`` and ``max``, and a
    choice ``choices``, ``[value, label]`` pairs.
    """
    table = _option_table()
    standard = sorted({own_renderer(style) for style in styles()})
    names = standard + sorted(
        name for name in RENDERERS
        if api.renderers.describe(name).tier == "showcase")
    out = []
    for name in names:
        info = RENDERERS[name]
        out.append({"name": name, "label": info["label"],
                    "tier": api.renderers.describe(name).tier,
                    "doc": info["doc"], "slower": info["slower"],
                    "options": [dict(option) for option in table[name]]})
    return out


def _options_key(options) -> str:
    return json.dumps({str(k): v for k, v in dict(options or {}).items()},
                      sort_keys=True)


def _engine_options(renderer: str, options: dict, genome) -> dict:
    """The page's options for ``renderer`` as the renderer's own
    ``renderer_params`` block: a nib in stems becomes font units.  An unknown
    renderer or option is a ``ValueError``; a bad value is passed on for the
    renderer to refuse in its own words."""
    if renderer not in RENDERERS:
        raise ValueError(f"no renderer {renderer!r} on this page; the "
                         f"renderers are {', '.join(RENDERERS)}")
    table = {option["key"]: option for option in _option_table()[renderer]}
    out = {}
    for key, value in options.items():
        if key not in table:
            raise ValueError(
                f"{renderer} has no option {key!r}"
                + (f"; its options are {', '.join(table)}" if table
                   else "; it has none"))
        option = table[key]
        if option["kind"] == "choice" and value not in [c[0] for c in option["choices"]]:
            raise ValueError(f"{renderer}: {key} must be one of "
                             f"{', '.join(c[0] for c in option['choices'])}, "
                             f"not {value!r}")
        number = (isinstance(value, (int, float))
                  and not isinstance(value, bool))
        if option.get("scale") == "stem" and number:
            if not value > 0:            # said in stems, before it is scaled
                raise ValueError(f"{renderer}: {key} must be greater than 0 "
                                 f"stems, not {value!r}")
            value = value * float(genome.weights["stem"])
        out[key] = value
    return out


@lru_cache(maxsize=8)
def _drawing(style: str, key: str, renderer: str, options_key: str):
    """The genome a renderer draws with: the style at ``key``, with the
    page's options for ``renderer`` in its ``renderer_params``."""
    genome = _genome(style, key)
    block = _engine_options(renderer, json.loads(options_key), genome)
    if not block:
        return genome
    params = dict(genome.renderer_params)
    params[renderer] = {**params.get(renderer, {}), **block}
    return dataclasses.replace(genome, renderer_params=params)


def _drawn_by(style: str, renderer: str) -> str:
    return "" if renderer == own_renderer(style) else renderer.capitalize() + " "


# ---------------------------------------------------------------------------
# drawing
# ---------------------------------------------------------------------------

def _metrics(genome) -> dict:
    m = genome.metrics
    return {key: float(m[key]) for key in
            ("upm", "ascender", "descender", "x_height", "cap_height")}


def _plain(error: Exception) -> str | None:
    """An engine refusal in plain words, as the page shows it after
    "cannot be drawn with these settings:", or ``None`` for a refusal the
    page wrote itself, already in words.  The engine's own text names its
    internals (the outline check, the resolver, a tunable's envelope)."""
    import re
    kind = type(error).__name__
    text = str(error)
    found = re.search(r"encloses (\d+) region\(s\) but the resolved glyph "
                      r"declares (\d+)", text)
    if found:
        if int(found.group(1)) > int(found.group(2)):
            return ("its strokes would run together and close off a space "
                    "the letter keeps open")
        return "a space the letter encloses would break open"
    codes = [d.code for d in getattr(error, "diagnostics", None) or ()
             if d.severity == "error"]
    if "tunable-unmarked-beyond-observed" in codes:
        return ("a dial is set past the range measured across the "
                "reference typefaces for this letter")
    if "spacing-unsolvable" in codes or "spacing is unsatisfiable" in text:
        return ("the spacing dials ask for more space beside a letter than "
                "its side can hold")
    if kind == "ValidationError":
        return "these settings break one of the style's rules"
    if kind == "FrameError":
        return "its ink would run past the box the letter is drawn in"
    if kind in ("ResolveError", "UnimplementedConstruct"):
        return "its strokes cannot be laid out at these settings"
    if kind in ("HygieneError", "ContractError", "UnsupportedTerminal"):
        return "its outline cannot be drawn cleanly at these settings"
    return None


def _message(error: Exception) -> str:
    """What a refusal says on the page: :func:`_plain`'s words for an
    engine refusal, else the refusal's own first line."""
    plain = _plain(error)
    return plain if plain is not None else _own_words(error)


def _own_words(error: Exception) -> str:
    diagnostics = getattr(error, "diagnostics", None)
    if diagnostics:
        errors = [d for d in diagnostics if d.severity == "error"]
        if errors:
            first = errors[0].message
            more = f" (and {len(errors) - 1} more)" if len(errors) > 1 else ""
            return f"{first}{more}"
    text = str(error).strip() or type(error).__name__
    return text.splitlines()[0]


def _build_one(style: str, key: str, genome, name: str, renderer: str):
    """One glyph's build.  The full rule set runs once per (style, settings);
    later glyphs skip it, which changes what is checked, never what is drawn.
    The rules read the corpus and the genome's dials, never the renderer, so
    one check serves every renderer.
    """
    from phene_type.model.errors import ValidationError   # internal: see above
    state = (style, key)
    if state in _checked and _checked[state] is not None:
        raise ValueError(_checked[state])
    level = "none" if state in _checked else "full"
    try:
        result = api.build(_corpus(), genome, renderer=renderer,
                           seed=genome.seed, epoch=0, validate=level,
                           glyphs=[name])
    except ValidationError as error:
        _checked[state] = _message(error)
        raise ValueError(_checked[state]) from None
    except Exception:
        _checked[state] = None          # the rule check ran before this failed
        raise
    _checked[state] = None
    return result


def _distinct(text: str) -> list[str]:
    seen: list[str] = []
    for ch in text:
        if ch not in seen:
            seen.append(ch)
    return seen


def draw(style: str, params, text: str, renderer: str | None = None,
         options=None) -> dict:
    """Outlines and advances for each distinct character of ``text``.

    Returns ``metrics`` (upm, ascender, descender, x-height and cap height in
    font units), ``glyphs`` -- one entry per distinct character the corpus
    has, in first-appearance order, holding ``char``, ``name`` and either
    ``d`` (an SVG path in font units, **y up**, already shifted by the left
    sidebearing, so it is the font's own glyph) and ``advance``, or ``error``
    -- ``missing``, the characters the corpus does not describe, and
    ``note``: what the page says beside the drawing where it is not quite
    what is selected (:func:`renderer_note`; :func:`corner_note` when the
    inside corner radius is moved under a renderer that does not read it),
    else ``None``.  A glyph's
    ``error`` is in plain words (:func:`_plain`).

    ``renderer`` is one of :func:`renderers`, the style's own when ``None``,
    and ``options`` maps its option keys to values in the page's terms (see
    :func:`renderers`); an option left out is at the renderer's default.

    A setting the engine cannot draw -- a dial, a renderer or an option -- is
    reported as each glyph's ``error``, never raised.  Every character is its own build, so a caller drawing a
    line progressively calls this with one character at a time.
    """
    names = _glyph_names()
    chars = _distinct(text)
    out = {"metrics": None, "glyphs": [], "note": None,
           "missing": [ch for ch in chars if ch not in names]}
    try:
        key = _key(params)
        renderer = _renderer(style, renderer)
        out["note"] = " ".join(note for note in (
            renderer_note(style, renderer),
            corner_note(style, renderer, params)) if note) or None
        genome = _drawing(style, key, renderer, _options_key(options))
        out["metrics"] = _metrics(genome)
    except Exception as error:      # a bad path, number, renderer or option
        message = _message(error)
        out["glyphs"] = [{"char": ch, "name": names[ch], "error": message}
                         for ch in chars if ch in names]
        return out
    for ch in chars:
        if ch not in names:
            continue
        name = names[ch]
        try:
            result = _build_one(style, key, genome, name, renderer)
            compiled = next(g for g in result.compiled if g.name == name)
            shift = compiled.left_sidebearing
            contours = [tuple(tuple((x + shift, y) for x, y in cubic)
                              for cubic in contour)
                        for contour in result.outlines.get(name, ())]
            out["glyphs"].append({"char": ch, "name": name,
                                  "d": api.to_svg_path(contours),
                                  "advance": compiled.advance})
        except Exception as error:
            out["glyphs"].append({"char": ch, "name": name,
                                  "error": _message(error)})
    return out


# ---------------------------------------------------------------------------
# the font
# ---------------------------------------------------------------------------

def _culprit(error: Exception) -> str | None:
    """The glyph an engine error names, when it names one."""
    head = str(error).split(":", 1)[0].split("/", 1)[0].strip()
    return head if head in _corpus().characters else None


def font_report(style: str, params, renderer: str | None = None,
                options=None) -> dict:
    """The whole font for a style, settings, renderer and options, and what
    it had to leave out.

    Returns ``{"bytes": <OTF>, "omitted": [<character>, ...], "family": ...,
    "file": ...}``.  Built with ``epoch=0``, so the same settings give the
    same bytes, and named ``PheneType <style> Custom`` so it does not pass
    for the shipped build -- ``PheneType <style> <Renderer> Custom`` when a
    renderer other than the style's own drew it (:data:`FAMILY`); ``file``
    is the name to save it under (:data:`FILE`).  ``renderer`` is the
    style's own when ``None``.  An unknown renderer or option, or a standard
    renderer the style is not written for, is a ``ValueError``.

    Far from a style's own settings the engine refuses some glyphs outright
    (a caret whose strokes no longer fit their frame at a heavy weight, say)
    and a build is all or nothing.  A font without its caret is still a font,
    so a glyph the engine names as the one it cannot draw is left out and the
    build run again, up to :data:`MAX_OMITTED` times; ``omitted`` lists those
    characters and the page says so.  Any other failure is raised.
    """
    import io
    renderer = _renderer(style, renderer)
    genome = _drawing(style, _key(params), renderer, _options_key(options))
    family = FAMILY.format(style=style, drawn=_drawn_by(style, renderer))
    names = list(_corpus().characters)
    chars = {name: char for char, name in _glyph_names().items()}
    omitted: list[str] = []
    while True:
        try:
            result = api.build(_corpus(), genome, renderer=renderer,
                               seed=genome.seed, epoch=0, family=family,
                               glyphs=None if not omitted else
                               [name for name in names if name not in omitted])
            break
        except Exception as error:
            name = _culprit(error)
            if name is None or name in omitted or len(omitted) >= MAX_OMITTED:
                raise
            omitted.append(name)
    buffer = io.BytesIO()
    result.font.save(buffer)
    return {"bytes": buffer.getvalue(),
            "omitted": [chars.get(name, name) for name in omitted],
            "family": family,
            "file": FILE.format(style=style,
                                drawn=_drawn_by(style, renderer).lower().replace(" ", "-"))}


def font(style: str, params, renderer: str | None = None,
         options=None) -> bytes:
    """:func:`font_report`'s font alone, as OTF bytes."""
    return font_report(style, params, renderer, options)["bytes"]
