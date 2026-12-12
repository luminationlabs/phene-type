"""Debug output for resolved glyphs: canonical JSON and skeleton SVG.

:func:`canonical_json` is the serialization TEST-PLAN §e.2 compares across runs
and platforms — sorted keys, floats rounded to 1e-6, no whitespace ambiguity —
and §f1 uses it with ``renderer_params`` stripped to assert that the resolver
is renderer-blind.

:func:`skeleton_svg` writes a dependency-free picture of the same data:
centerlines, node markers by kind, terminal directions, counter mouth chords
and the metric lines.  It exists so a human (or an agent) can *look* at a
skeleton instead of reading coordinates, which is how the arch's springing
point, the s's single inflection and g's two loops get checked.
"""

from __future__ import annotations

import json
from dataclasses import asdict, is_dataclass
from pathlib import Path
from typing import Any, Iterable, Mapping

from phene_type.model.resolved import ResolvedGlyph

__all__ = ["canonical_json", "glyph_dict", "skeleton_dict", "skeleton_svg",
           "write_skeletons"]

_ROUND = 6


def _clean(value: Any) -> Any:
    if isinstance(value, float):
        rounded = round(value, _ROUND)
        return 0.0 if rounded == 0.0 else rounded
    if isinstance(value, Mapping):
        return {str(key): _clean(value[key]) for key in sorted(value, key=str)}
    if isinstance(value, (list, tuple)):
        return [_clean(item) for item in value]
    return value


def glyph_dict(glyph: ResolvedGlyph, *, renderer_params: bool = True
               ) -> dict[str, Any]:
    """Plain-data image of a glyph, floats rounded, mappings key-sorted.

    An **absent optional** is omitted rather than dumped as ``null``, which is
    what keeps this image additive: ``taper:`` gave
    :class:`~phene_type.model.resolved.Segment` a new field, no shipped segment
    declares one, and a dump that wrote ``"taper": null`` on every segment
    would move every frozen skeleton baseline in the suite for a construct
    nothing adopts.  A segment that HAS a taper says so and one that has none
    says nothing, exactly as the description does.
    """
    assert is_dataclass(glyph)
    data = _clean(asdict(glyph))
    for segment in data["segments"]:
        if segment.get("taper") is None:
            segment.pop("taper", None)
    # the same rule for the style's stress: 0 is the vertical axis, the
    # identity, which every genome that states none draws
    if not data["style"].get("stress"):
        data["style"].pop("stress", None)
    if not renderer_params:
        data["style"].pop("renderer_params", None)
    return data


def skeleton_dict(glyph: ResolvedGlyph) -> dict[str, Any]:
    """The SKELETON view of a glyph: what the shape stage produced.: ``StyleSlice`` embeds the whole parameter environment,
    so literal dump identity is unachievable for ANY parameter change.  What
    IS comparable is the skeleton -- segments, counters and node positions --
    and that is the object F12's behavioural half asserts byte-identical
    across a bridge-free presentation change.
    """
    data = _clean(asdict(glyph))
    # The carried ``style`` slices are the SAME plumbing exemption §5.3 names
    # for ``StyleSlice``, one level down: ``role_style`` copies a role's
    # parameters verbatim onto each segment, and ``junction.style`` copies the
    # junction role, because that is how presentation values REACH renderers.
    # A copy is not a consumption, and it is not skeleton either -- the
    # skeleton is where the geometry is.
    segments = [{k: v for k, v in segment.items() if k != "style"}
                for segment in data["segments"]]
    counters = [{k: v for k, v in counter.items() if k != "style"}
                for counter in data["counters"]]
    return {"segments": segments,
            "counters": counters,
            "nodes": {j["id"]: j["position"] for j in data["junctions"]},
            "terminals": {t["id"]: t.get("position") for t in data["terminals"]}}


def canonical_json(glyphs: Mapping[str, ResolvedGlyph], *,
                   renderer_params: bool = True) -> str:
    """Canonical JSON for a whole glyph set (TEST-PLAN §e.2)."""
    payload = {name: glyph_dict(glyphs[name], renderer_params=renderer_params)
               for name in sorted(glyphs)}
    return json.dumps(payload, sort_keys=True, indent=2, ensure_ascii=True)


# ---------------------------------------------------------------------------
# skeleton SVG
# ---------------------------------------------------------------------------

_NODE_COLOUR = {
    "branch": "#d62728", "tee": "#ff7f0e", "joint": "#9467bd",
    "tangent": "#2ca02c", "cross": "#8c564b",
    "apex": "#17becf", "vertex": "#bcbd22",
}


def _path(cubics: Iterable[tuple[tuple[float, float], ...]]) -> str:
    parts: list[str] = []
    for index, cubic in enumerate(cubics):
        (x0, y0), (x1, y1), (x2, y2), (x3, y3) = cubic
        if index == 0:
            parts.append(f"M {x0:.3f} {y0:.3f}")
        parts.append(f"C {x1:.3f} {y1:.3f} {x2:.3f} {y2:.3f} {x3:.3f} {y3:.3f}")
    return " ".join(parts)


def skeleton_svg(glyph: ResolvedGlyph, *, margin: float = 120.0) -> str:
    """An SVG picture of one resolved skeleton, in font units, y flipped.

    Centerlines are drawn as thin strokes with a translucent band of the
    nominal stem width behind them, so the ink the renderer will produce is
    roughly visible; junctions are coloured discs, terminals are short arrows
    along ``direction_deg``, and mouth chords are dashed.
    """
    frame = glyph.frame
    top = max(frame.ascender, frame.x_height) + margin
    bottom = min(frame.descender, 0.0) - margin
    width = frame.body_right + 2 * margin
    height = top - bottom
    def fy(y: float) -> float:
        return top - y
    out: list[str] = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width:.0f}" '
        f'height="{height:.0f}" viewBox="{-margin:.0f} 0 {width:.0f} '
        f'{height:.0f}" font-family="monospace" font-size="34">',
        f'<rect x="{-margin:.0f}" y="0" width="{width:.0f}" height="{height:.0f}" '
        f'fill="#ffffff"/>',
    ]
    for label, y, colour in (("baseline", 0.0, "#999"),
                             ("x_height", frame.x_height, "#bbb"),
                             ("cap_height", frame.cap_height, "#ddd"),
                             ("descender", frame.descender, "#bbb")):
        out.append(f'<line x1="{-margin:.0f}" y1="{fy(y):.1f}" '
                   f'x2="{frame.body_right + margin:.1f}" y2="{fy(y):.1f}" '
                   f'stroke="{colour}" stroke-width="2"/>')
        out.append(f'<text x="{-margin + 4:.0f}" y="{fy(y) - 6:.1f}" '
                   f'fill="{colour}">{label}</text>')
    for x in (frame.body_left, frame.body_right):
        out.append(f'<line x1="{x:.1f}" y1="0" x2="{x:.1f}" y2="{height:.0f}" '
                   f'stroke="#eee" stroke-width="2"/>')
    stem = glyph.style.stem_width
    for segment in glyph.segments:
        flipped = tuple(tuple((x, fy(y)) for x, y in cubic)
                        for cubic in segment.centerline)
        path = _path(flipped)
        out.append(f'<path d="{path}" fill="none" stroke="#000" '
                   f'stroke-opacity="0.12" stroke-width="{stem:.1f}" '
                   f'stroke-linecap="round"/>')
        out.append(f'<path d="{path}" fill="none" stroke="#1f77b4" '
                   f'stroke-width="4"/>')
        mid = segment.centerline[len(segment.centerline) // 2][0]
        out.append(f'<text x="{mid[0] + 8:.1f}" y="{fy(mid[1]) - 8:.1f}" '
                   f'fill="#1f77b4">{segment.id.split(".", 1)[-1]}</text>')
    for counter in glyph.counters:
        if counter.opening_chord is None:
            continue
        (x0, y0), (x1, y1) = counter.opening_chord
        out.append(f'<line x1="{x0:.1f}" y1="{fy(y0):.1f}" x2="{x1:.1f}" '
                   f'y2="{fy(y1):.1f}" stroke="#e377c2" stroke-width="4" '
                   f'stroke-dasharray="12 8"/>')
    for junction in glyph.junctions:
        x, y = junction.position
        colour = _NODE_COLOUR.get(junction.kind, "#000")
        out.append(f'<circle cx="{x:.1f}" cy="{fy(y):.1f}" r="11" fill="{colour}"/>')
        out.append(f'<text x="{x + 14:.1f}" y="{fy(y) + 12:.1f}" fill="{colour}">'
                   f'{junction.id} ({junction.kind})</text>')
    import math
    for terminal in glyph.terminals:
        x, y = terminal.position
        angle = math.radians(terminal.direction_deg)
        out.append(f'<circle cx="{x:.1f}" cy="{fy(y):.1f}" r="9" fill="none" '
                   f'stroke="#000" stroke-width="4"/>')
        out.append(f'<line x1="{x:.1f}" y1="{fy(y):.1f}" '
                   f'x2="{x + 60 * math.cos(angle):.1f}" '
                   f'y2="{fy(y + 60 * math.sin(angle)):.1f}" stroke="#000" '
                   f'stroke-width="3"/>')
        out.append(f'<text x="{x + 14:.1f}" y="{fy(y) - 14:.1f}" fill="#000">'
                   f'{terminal.id}</text>')
    out.append(f'<text x="{-margin + 4:.0f}" y="{height - 12:.0f}" fill="#333">'
               f'{glyph.name}</text>')
    out.append("</svg>")
    return "\n".join(out)


def write_skeletons(glyphs: Mapping[str, ResolvedGlyph], directory: Path) -> list[Path]:
    """Write one ``<glyph>.svg`` per resolved glyph; returns the paths written."""
    directory.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    for name in sorted(glyphs):
        path = directory / f"{name}.svg"
        path.write_text(skeleton_svg(glyphs[name]), encoding="utf-8")
        written.append(path)
    return written
