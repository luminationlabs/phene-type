"""The Python half of the web playground: describe a style, draw glyphs, build a font.

The page's Web Worker imports this module under Pyodide; the tests import it
natively.  It touches nothing but ``phene_type.api`` (and, in one place, the
engine's error type for a failed rule check, and in another the showcase
renderers' modules for their options' defaults), it imports no JavaScript, and
every function returns plain data -- ``bytes`` for the font, JSON-ready
dictionaries and lists for everything else.

A visitor's settings arrive as ``params``: a mapping of dotted dial paths to
numbers, exactly what :meth:`Genome.with_params` takes.  An empty mapping is
the style as it ships.

The renderer is a second choice, independent of the style: ``renderer`` names
one of :func:`renderers` and ``options`` maps that renderer's option keys to
values, again only the ones moved from the default.  Any style can be drawn
by any renderer.

The functions:

* :func:`styles` -- the shipped genome names (a genome is a style file);
* :func:`describe` -- the dials of one style, with slider ranges;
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

from phene_type import api

#: Blocks in the order the page lists them, with the heading each one gets.
GROUPS = (
    ("weights", "Weights"),
    ("metrics", "Vertical metrics"),
    ("widths", "Widths"),
    ("roles", "Roles, lowercase and figures"),
    ("cap_roles", "Roles, capitals"),
    ("counters", "Counters"),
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
#: another, and from about 1.2 the caret already has (see :func:`font_report`).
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
#: corners of the whole sliders refuse an @ or an s once the weight reaches
#: 1.3.  At the corners of these spans only the heaviest refuses, and only
#: an @ (demo-contrast, narrow, full contrast) or an s (humanist, wide, short
#: x-height): rare, and the page eases a refused surprise back.  The weight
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
#: ``{drawn}`` is empty for the default renderer, else the renderer's name,
#: capitalised, and a space: ``PheneType humanist Stencil Custom``.
FAMILY = "PheneType {style} {drawn}Custom"
#: File name of a downloaded font, on the same rule:
#: ``PheneType-humanist-stencil-custom.otf``.
FILE = "PheneType-{style}-{drawn}custom.otf"

#: The renderer the page draws with until the visitor picks another: the
#: standard one every shipped style is written for.
RENDERER = "grotesque"

#: What each renderer on the page's menu does, in plain words, and how much
#: longer than :data:`RENDERER` it takes to build a whole font, where that is
#: worth saying (measured natively, ``neutral-grotesque``, seed 0: grotesque
#: 3.9 s, broadnib 2.0 s, stencil 4.0 s, handdrawn 5.1 s, inline 7.0 s).
#:
#: ``monoline`` and ``serif`` are registered but not offered.  ``monoline``
#: draws every stroke at one width straight on the skeleton: it is a check of
#: the skeleton, not a way to draw a typeface.  ``serif`` is written for the
#: serif preview style, which the page does not list (a serif typeface
#: differs from a sans in its genome as much as in its renderer); on the sans
#: styles the page lists it puts serifs on letters proportioned for none.
RENDERERS = {
    "grotesque": {
        "label": "grotesque (standard)",
        "doc": "The standard renderer: each stroke drawn at the weight the "
               "style gives it, thick and thin as the reference typefaces are.",
        "slower": None,
    },
    "broadnib": {
        "label": "broadnib",
        "doc": "Written with a broad-edged pen held at one angle: thick where "
               "a stroke runs across the nib, hairline where it runs along "
               "it. The style's weights are not read.",
        "slower": None,
    },
    "handdrawn": {
        "label": "handdrawn",
        "doc": "Redrawn by a confident marker-pen hand: letters lean and "
               "bounce, strokes bow and the pen's width breathes.",
        "slower": None,
    },
    "inline": {
        "label": "inline",
        "doc": "The standard letter with a thin white line cut down the "
               "middle of every stroke.",
        "slower": "about twice as long",
    },
    "stencil": {
        "label": "stencil",
        "doc": "The standard letter with every closed counter cut open by "
               "narrow bridges, as a stencil needs.",
        "slower": None,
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
    return _base(style).with_params(params) if params else _base(style)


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


def _dial(dial, axes) -> dict:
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
    out = {
        "path": dial.path,
        "value": value,
        "min": round(math.floor(low / step) * step, places),
        "max": round(math.ceil(high / step) * step, places),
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
    """
    genome = _base(style)
    axes = api.load_axes()
    dials = {}
    for dial in api.describe_genome(genome, corpus=_corpus()):
        if dial.path in NOT_DIALS:
            continue
        if isinstance(dial.value, bool) or not isinstance(dial.value, (int, float)):
            continue
        dials[dial.path] = _dial(dial, axes)
    dials[WEIGHT] = {
        "path": WEIGHT, "value": 1.0, "min": WEIGHT_RANGE[0],
        "max": WEIGHT_RANGE[1], "step": 0.01, "band": None, "neutral": None,
        "geared": None, "drives": list(WEIGHT_DRIVES),
        "doc": "One weight for the whole font: multiplies both stem weights, "
               "keeping the ratio the style chose.",
    }
    main = [path for path in dials if path.startswith("axes.")]
    main += [WEIGHT] + [path for path in MAIN_DIALS if path in dials]
    groups = []
    for block, label in GROUPS:
        members = [dials[path] for path in dials
                   if path.split(".", 1)[0] == block and path not in main]
        if members:
            groups.append({"kind": block, "label": label, "dials": members})
    listed = {d["path"] for g in groups for d in g["dials"]} | set(main)
    rest = [dials[path] for path in dials if path not in listed]
    if rest:
        groups.append({"kind": "other", "label": "Other", "dials": rest})
    return {
        "style": style,
        "renderer": genome.renderer,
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
    """The renderers the page offers, :data:`RENDERER` first.

    Each has its ``name``, a menu ``label``, its ``tier`` (``"standard"`` or
    ``"showcase"``, as the engine declares it), ``doc`` (what it does, in
    plain words), ``slower`` (how much longer than :data:`RENDERER` a whole
    font takes, or ``None``) and ``options``: one entry per option, with
    ``key``, ``label``, ``kind`` (``"range"``, ``"choice"`` or ``"seed"``),
    the default ``value``, ``doc`` and ``unit``; a range has ``min``,
    ``max`` and ``step``, a seed its whole-number ``min`` and ``max``, and a
    choice ``choices``, ``[value, label]`` pairs.
    """
    table = _option_table()
    names = [RENDERER] + sorted(name for name in RENDERERS if name != RENDERER)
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


def _drawn_by(renderer: str) -> str:
    return "" if renderer == RENDERER else renderer.capitalize() + " "


# ---------------------------------------------------------------------------
# drawing
# ---------------------------------------------------------------------------

def _metrics(genome) -> dict:
    m = genome.metrics
    return {key: float(m[key]) for key in
            ("upm", "ascender", "descender", "x_height", "cap_height")}


def _message(error: Exception) -> str:
    diagnostics = getattr(error, "diagnostics", None)
    if diagnostics:
        errors = [d for d in diagnostics if d.severity == "error"]
        if errors:
            first = errors[0].message
            more = f" (and {len(errors) - 1} more)" if len(errors) > 1 else ""
            return f"{first}{more}"
    text = str(error).strip() or type(error).__name__
    return text.splitlines()[0]


def _build_one(style: str, key: str, genome, name: str,
               renderer: str = RENDERER):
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


def draw(style: str, params, text: str, renderer: str = RENDERER,
         options=None) -> dict:
    """Outlines and advances for each distinct character of ``text``.

    Returns ``metrics`` (upm, ascender, descender, x-height and cap height in
    font units), ``glyphs`` -- one entry per distinct character the corpus
    has, in first-appearance order, holding ``char``, ``name`` and either
    ``d`` (an SVG path in font units, **y up**, already shifted by the left
    sidebearing, so it is the font's own glyph) and ``advance``, or ``error``
    -- and ``missing``, the characters the corpus does not describe.

    ``renderer`` is one of :func:`renderers` and ``options`` maps its option
    keys to values in the page's terms (see :func:`renderers`); an option
    left out is at the renderer's default.

    A setting the engine cannot draw -- a dial, a renderer or an option -- is
    reported as each glyph's ``error``, never raised.  Every character is its own build, so a caller drawing a
    line progressively calls this with one character at a time.
    """
    names = _glyph_names()
    chars = _distinct(text)
    out = {"metrics": None, "glyphs": [],
           "missing": [ch for ch in chars if ch not in names]}
    try:
        key = _key(params)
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


def font_report(style: str, params, renderer: str = RENDERER,
                options=None) -> dict:
    """The whole font for a style, settings, renderer and options, and what
    it had to leave out.

    Returns ``{"bytes": <OTF>, "omitted": [<character>, ...], "family": ...,
    "file": ...}``.  Built with ``epoch=0``, so the same settings give the
    same bytes, and named ``PheneType <style> Custom`` so it does not pass
    for the shipped build -- ``PheneType <style> <Renderer> Custom`` when a
    renderer other than :data:`RENDERER` drew it (:data:`FAMILY`); ``file``
    is the name to save it under (:data:`FILE`).  An unknown renderer or
    option is a ``ValueError``.

    Far from a style's own settings the engine refuses some glyphs outright
    (a caret whose strokes no longer fit their frame at a heavy weight, say)
    and a build is all or nothing.  A font without its caret is still a font,
    so a glyph the engine names as the one it cannot draw is left out and the
    build run again, up to :data:`MAX_OMITTED` times; ``omitted`` lists those
    characters and the page says so.  Any other failure is raised.
    """
    import io
    genome = _drawing(style, _key(params), renderer, _options_key(options))
    family = FAMILY.format(style=style, drawn=_drawn_by(renderer))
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
                                drawn=_drawn_by(renderer).lower().replace(" ", "-"))}


def font(style: str, params, renderer: str = RENDERER, options=None) -> bytes:
    """:func:`font_report`'s font alone, as OTF bytes."""
    return font_report(style, params, renderer, options)["bytes"]
