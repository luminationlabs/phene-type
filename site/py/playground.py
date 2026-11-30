"""The Python half of the web playground: describe a style, draw glyphs, build a font.

The page's Web Worker imports this module under Pyodide; the tests import it
natively.  It touches nothing but ``phene_type.api`` (and, in one place, the
engine's error type for a failed rule check), it imports no JavaScript, and
every function returns plain data -- ``bytes`` for the font, JSON-ready
dictionaries and lists for everything else.

A visitor's settings arrive as ``params``: a mapping of dotted dial paths to
numbers, exactly what :meth:`Genome.with_params` takes.  An empty mapping is
the style as it ships.

The functions:

* :func:`styles` -- the shipped genome names (a genome is a style file);
* :func:`describe` -- the dials of one style, with slider ranges;
* :func:`draw` -- SVG outlines and advance widths for the characters of a
  text, one build per character, so the page can call it one character at a
  time and drop work that a newer setting has made stale;
* :func:`font` -- the whole font as OTF bytes.
"""

from __future__ import annotations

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

#: Dials shown as the main knobs after the style's own axes, when it has them.
MAIN_DIALS = ("widths.scale", "weights.stem", "weights.cap_stem",
              "metrics.x_height")

#: Numeric genome values that are not design dials and get no slider.
NOT_DIALS = frozenset({"metrics.upm"})

#: The range a shared knob (``axes.*``) moves in.  A value outside it leaves
#: the observed envelope and must be spelled ``beyond-observed(...)``.
AXIS_RANGE = (0.0, 1.0)

#: Family name of a downloaded font: the visitor's own build of a style.
FAMILY = "PheneType {style} Custom"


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


@lru_cache(maxsize=8)
def _genome(style: str, key: str):
    params = json.loads(key)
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
        "geared": dial.kind.split(":", 1)[1] if dial.kind.startswith("axis:") else None,
    }
    if dial.path.startswith("axes."):
        axis = axes[dial.path.split(".", 1)[1]]
        out["doc"] = axis.doc
        out["drives"] = sorted(axis.drives)
    return out


def describe(style: str) -> dict:
    """The knobs of one style.

    ``knobs`` holds the main ones: the style's shared axes (only a genome that
    states one has it), then ``widths.scale``, the two stem weights (glyphs
    drawn on the x-height frame, and on the cap-height frame) and the
    x-height.  ``groups`` holds every other numeric dial, grouped by the
    genome block it lives in.  Each dial carries its ``value``, a slider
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
    main = [path for path in dials if path.startswith("axes.")]
    main += [path for path in MAIN_DIALS if path in dials]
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


def _build_one(style: str, key: str, genome, name: str):
    """One glyph's build.  The full rule set runs once per (style, settings);
    later glyphs skip it, which changes what is checked, never what is drawn.
    """
    from phene_type.model.errors import ValidationError   # internal: see above
    state = (style, key)
    if state in _checked and _checked[state] is not None:
        raise ValueError(_checked[state])
    level = "none" if state in _checked else "full"
    try:
        result = api.build(_corpus(), genome, renderer=genome.renderer,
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


def draw(style: str, params, text: str) -> dict:
    """Outlines and advances for each distinct character of ``text``.

    Returns ``metrics`` (upm, ascender, descender, x-height and cap height in
    font units), ``glyphs`` -- one entry per distinct character the corpus
    has, in first-appearance order, holding ``char``, ``name`` and either
    ``d`` (an SVG path in font units, **y up**, already shifted by the left
    sidebearing, so it is the font's own glyph) and ``advance``, or ``error``
    -- and ``missing``, the characters the corpus does not describe.

    A setting the engine cannot draw is reported as each glyph's ``error``,
    never raised.  Every character is its own build, so a caller drawing a
    line progressively calls this with one character at a time.
    """
    names = _glyph_names()
    chars = _distinct(text)
    out = {"metrics": None, "glyphs": [],
           "missing": [ch for ch in chars if ch not in names]}
    try:
        key = _key(params)
        genome = _genome(style, key)
        out["metrics"] = _metrics(genome)
    except Exception as error:                  # a bad path or a bad number
        message = _message(error)
        out["glyphs"] = [{"char": ch, "name": names[ch], "error": message}
                         for ch in chars if ch in names]
        return out
    for ch in chars:
        if ch not in names:
            continue
        name = names[ch]
        try:
            result = _build_one(style, key, genome, name)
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

def font(style: str, params) -> bytes:
    """The whole font for a style and settings, as OTF bytes.

    Built with ``epoch=0``, so the same settings give the same bytes, and
    named ``PheneType <style> Custom`` so it does not pass for the shipped
    build.  Raises when the settings cannot be built.
    """
    import io
    genome = _genome(style, _key(params))
    result = api.build(_corpus(), genome, renderer=genome.renderer,
                       seed=genome.seed, epoch=0,
                       family=FAMILY.format(style=style))
    buffer = io.BytesIO()
    result.font.save(buffer)
    return buffer.getvalue()
