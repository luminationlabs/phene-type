#!/usr/bin/env python3
"""The README's four figures, drawn from the real pipeline.

    python tools/readme_figures.py            # write docs/figures/*-{light,dark}.svg
    python tools/readme_figures.py --check    # fail if a tracked SVG differs

Every coordinate in every figure is read from the engine for a named genome,
renderer and seed -- nothing is drawn by hand -- so the SVGs are GENERATED
files: this tool is their source, and a re-run reproduces them byte for byte
(no timestamps, fixed number formatting, sorted iteration).

Each figure is written twice, ``<name>-light.svg`` and ``<name>-dark.svg``,
with a fixed palette each (see :func:`themed`):

``pipeline.svg``
    One description per row, left to right: the YAML from ``corpus/``; the
    resolved skeleton (centrelines, junctions, ends, the named parts) on the
    frame's metric lines; the renderer's stroke rails and ribs, the weight
    the genome applies; the compiled glyph's contour with its on-curve points
    and handles; and the filled glyph.  The last two are read back out of the
    compiled OpenType font.
``styles.svg``
    The same three descriptions built by every shipped genome, the slab
    preview and the monoline renderer, each over its own resolved centrelines.
``provenance.svg``
    One glyph with three dimensions, each tagged with where its number comes
    from: two genome values (with the population mean they were generated
    from) and one ledger row (with the genome's tunable delta on top).  Every
    number is read through the engine and checked against the geometry drawn.
``specimen.svg``
    Set text in every style the release builds, the slab preview included:
    each full font's own compiled outlines, placed by its advance widths and
    its kerning, as the specimen sign-off sheet sets them.  Outlines and
    positions are whole font units, written as integers under one scale per
    line.
``showcase.svg``
    The neutral grotesque set by each renderer of the showcase tier, laid out
    as the specimen is: one genome, four renderers, so what differs between
    the blocks is the renderer alone.

The stroke rails are the grotesque renderer's own (`_build_strokes`, then
`_regulate_counters`, then `_Stroke.rail_point`), an internal seam read here
for illustration only, as ``docs/API.md`` §2 allows a tool to.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from dataclasses import dataclass
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
for _path in (REPO / "tools", REPO / "src"):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

from fontTools.pens.recordingPen import RecordingPen            # noqa: E402

from phene_type import api                                      # noqa: E402

OUT = REPO / "docs" / "figures"

#: Pinned, never a command's default: the genome, the renderer and the seed
#: every figure but the styles grid is drawn with.
GENOME = "neutral-grotesque"
RENDERER = "grotesque"
SEED = 7

#: the styles grid: (label, genome, preview, renderer), in reading order
STYLES = (
    ("neutral-grotesque", "neutral-grotesque", False, "grotesque"),
    ("humanist", "humanist", False, "grotesque"),
    ("demo-contrast", "demo-contrast", False, "grotesque"),
    ("test-double-storey", "test-double-storey", False, "grotesque"),
    ("test-single-storey", "test-single-storey", False, "grotesque"),
    ("serif-slab (preview)", "serif-slab", True, "serif"),
    ("neutral-grotesque", "neutral-grotesque", False, "monoline"),
)
WORD = ("R", "a", "g")

WIDTH = 1200


# ---------------------------------------------------------------------------
# numbers and the SVG writer
# ---------------------------------------------------------------------------

def num(value: float, places: int = 1) -> str:
    """A coordinate at fixed precision, trailing zeros dropped, never ``-0``."""
    text = f"{value:.{places}f}"
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return "0" if text in ("-0", "") else text


def esc(text: str) -> str:
    return (text.replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;"))


STYLE = """
text{font-family:system-ui,-apple-system,sans-serif;fill:#1f2328}
.mono{font-family:ui-monospace,monospace}
.t-title{font-size:16px;font-weight:600}
.t-head{font-size:15px;font-weight:600}
.t-body{font-size:13px}
.t-small{font-size:12px}
.t-code{font-size:12.5px}
.muted{fill:#656d76}
.c-genome{fill:#0969da}
.c-ledger{fill:#bc4c00}
.metric{stroke:#afb8c1;stroke-width:0.8;fill:none}
.frame{stroke:#d0d7de;stroke-width:0.8;fill:none;stroke-dasharray:3 3}
.rule{stroke:#d0d7de;stroke-width:1;fill:none}
.centre{stroke:#1f2328;stroke-width:1.6;fill:none;stroke-linecap:round}
.centre-faint{stroke:#1f2328;stroke-width:1;fill:none;opacity:.35}
.ghost{stroke:#ffffff;stroke-width:1.1;fill:none;opacity:.8}
.node{fill:#1f2328}
.end{fill:#ffffff;stroke:#1f2328;stroke-width:1.2}
.rail{stroke:#0969da;stroke-width:1.1;fill:none}
.rib{stroke:#0969da;stroke-width:.6;fill:none;opacity:.6}
.outline{stroke:#1f2328;stroke-width:1.1;fill:none}
.handle{stroke:#8c959f;stroke-width:.7;fill:none}
.on{fill:#1f2328}
.off{fill:#ffffff;stroke:#1f2328;stroke-width:.9}
.ink{fill:#1f2328}
.ink-soft{fill:#1f2328;opacity:.12}
.leader{stroke:#656d76;stroke-width:.8;fill:none}
.dim-genome{stroke:#0969da;stroke-width:1.2;fill:none}
.dim-ledger{stroke:#bc4c00;stroke-width:1.2;fill:none}
.ext{stroke:#8c959f;stroke-width:.7;fill:none;stroke-dasharray:2 2}
.dot-genome{fill:#0969da}
.dot-ledger{fill:#bc4c00}
.dot-plain{fill:#656d76}
.panel{fill:#f6f8fa;stroke:none}
.step{fill:#1f2328}
text.t-step{font-size:12.5px;font-weight:700;fill:#ffffff}
@media (prefers-color-scheme:dark){
text{fill:#e6edf3}
.muted{fill:#9198a1}
.c-genome{fill:#4493f8}
.c-ledger{fill:#f0883e}
.metric{stroke:#3d444d}
.frame{stroke:#3d444d}
.rule{stroke:#3d444d}
.centre{stroke:#e6edf3}
.centre-faint{stroke:#e6edf3}
.ghost{stroke:#0d1117}
.node{fill:#e6edf3}
.end{fill:#0d1117;stroke:#e6edf3}
.rail{stroke:#4493f8}
.rib{stroke:#4493f8}
.outline{stroke:#e6edf3}
.handle{stroke:#6e7681}
.on{fill:#e6edf3}
.off{fill:#0d1117;stroke:#e6edf3}
.ink{fill:#e6edf3}
.ink-soft{fill:#e6edf3;opacity:.14}
.leader{stroke:#9198a1}
.dim-genome{stroke:#4493f8}
.dim-ledger{stroke:#f0883e}
.ext{stroke:#6e7681}
.dot-genome{fill:#4493f8}
.dot-ledger{fill:#f0883e}
.dot-plain{fill:#9198a1}
.panel{fill:#161b22}
.step{fill:#e6edf3}
text.t-step{fill:#0d1117}
}
"""


class Svg:
    """A list of elements and the document around them."""

    def __init__(self, width: float, height: float, title: str, desc: str):
        self.width, self.height = width, height
        self.title, self.desc = title, desc
        self.parts: list[str] = []

    def add(self, element: str) -> None:
        self.parts.append(element)

    def path(self, d: str, cls: str) -> None:
        if d:
            self.add(f'<path class="{cls}" d="{d}"/>')

    def line(self, a, b, cls: str) -> None:
        self.add(f'<line class="{cls}" x1="{num(a[0])}" y1="{num(a[1])}" '
                 f'x2="{num(b[0])}" y2="{num(b[1])}"/>')

    def circle(self, p, r: float, cls: str) -> None:
        self.add(f'<circle class="{cls}" cx="{num(p[0])}" cy="{num(p[1])}" '
                 f'r="{num(r, 2)}"/>')

    def square(self, p, half: float, cls: str) -> None:
        self.add(f'<rect class="{cls}" x="{num(p[0] - half)}" '
                 f'y="{num(p[1] - half)}" width="{num(2 * half, 2)}" '
                 f'height="{num(2 * half, 2)}"/>')

    def rect(self, x, y, w, h, cls: str, r: float = 0) -> None:
        self.add(f'<rect class="{cls}" x="{num(x)}" y="{num(y)}" '
                 f'width="{num(w)}" height="{num(h)}" rx="{num(r)}"/>')

    def text(self, x, y, content: str, cls: str, anchor: str = "start",
             raw: bool = False) -> None:
        body = content if raw else esc(content)
        extra = "" if anchor == "start" else f' text-anchor="{anchor}"'
        self.add(f'<text class="{cls}" x="{num(x)}" y="{num(y)}"{extra}>'
                 f'{body}</text>')

    def render(self) -> str:
        head = (f'<svg xmlns="http://www.w3.org/2000/svg" '
                f'viewBox="0 0 {num(self.width)} {num(self.height)}" '
                f'width="{num(self.width)}" height="{num(self.height)}" '
                f'role="img" aria-labelledby="title desc">')
        return "\n".join([
            head,
            f'<title id="title">{esc(self.title)}</title>',
            f'<desc id="desc">{esc(self.desc)}</desc>',
            "<style>" + STYLE.strip().replace("\n", "") + "</style>",
            *self.parts,
            "</svg>",
        ]) + "\n"


@dataclass(frozen=True)
class View:
    """Font units (y up) to figure units (y down): ``x0 + s*x, y0 - s*y``."""

    x0: float
    y0: float
    s: float

    def __call__(self, p) -> tuple[float, float]:
        return (self.x0 + self.s * p[0], self.y0 - self.s * p[1])


def cubic_path(cubics, view: View, *, close: bool = False) -> str:
    """Consecutive cubics as one ``M C C ...`` path, moving when they break."""
    out: list[str] = []
    last = None
    for p0, p1, p2, p3 in cubics:
        if last is None or math.dist(last, p0) > 1e-6:
            x, y = view(p0)
            out.append(f"M{num(x)} {num(y)}")
        pts = [view(p) for p in (p1, p2, p3)]
        out.append("C" + " ".join(f"{num(x)} {num(y)}" for x, y in pts))
        last = p3
    if close and out:
        out.append("Z")
    return "".join(out)


def polyline(points, view: View, *, close: bool = False) -> str:
    pts = [view(p) for p in points]
    if not pts:
        return ""
    body = "L".join(f"{num(x)} {num(y)}" for x, y in pts)
    return "M" + body + ("Z" if close else "")


# ---------------------------------------------------------------------------
# the engine, read
# ---------------------------------------------------------------------------

_CORPUS = None
_BUILDS: dict[tuple, object] = {}


def corpus():
    global _CORPUS
    if _CORPUS is None:
        _CORPUS = api.load_corpus()
    return _CORPUS


def genome_of(name: str, preview: bool = False):
    return api.load_genome(name, preview=preview)


def build(name: str, renderer: str, glyphs, preview: bool = False):
    key = (name, preview, renderer, tuple(glyphs))
    if key not in _BUILDS:
        _BUILDS[key] = api.build(corpus(), genome_of(name, preview),
                                 renderer=renderer, seed=SEED,
                                 glyphs=list(glyphs), epoch=0)
    return _BUILDS[key]


@dataclass(frozen=True)
class FontGlyph:
    """One glyph read back out of the compiled font, in body coordinates."""

    ops: tuple           # RecordingPen operations, shifted into body units
    advance: float       # the font's advance width
    lsb_shift: float     # font x minus body x


def _bbox_xmin_contours(contours) -> float:
    return min(min(p[0] for p in seg) for contour in contours
               for seg in contour)


def font_glyph(result, name: str) -> FontGlyph:
    """The compiled glyph, moved back onto the resolver's body coordinates.

    The compiler places the contour at its left sidebearing; the shift is the
    difference of the two left extremes, checked to be a whole unit."""
    pen = RecordingPen()
    result.font.getGlyphSet()[name].draw(pen)
    xs = [pt[0] for _, args in pen.value for pt in args]
    shift = min(xs) - _bbox_xmin_contours(result.outlines[name])
    if abs(shift - round(shift)) > 1e-6:
        raise SystemExit(f"{name}: font and contours differ by a fraction")
    ops = tuple((op, tuple((x - shift, y) for x, y in args))
                for op, args in pen.value)
    advance = float(result.font["hmtx"][name][0])
    return FontGlyph(ops=ops, advance=advance, lsb_shift=float(shift))


def glyph_path(glyph: FontGlyph, view: View, dx: float = 0.0) -> str:
    out = []
    for op, args in glyph.ops:
        pts = [view((x + dx, y)) for x, y in args]
        coords = " ".join(f"{num(x)} {num(y)}" for x, y in pts)
        if op == "moveTo":
            out.append("M" + coords)
        elif op == "lineTo":
            out.append("L" + coords)
        elif op == "curveTo":
            out.append("C" + coords)
        elif op == "qCurveTo":
            out.append("Q" + coords)
        elif op in ("closePath", "endPath"):
            out.append("Z")
    return "".join(out)


def strokes_of(result, name: str, genome_name: str, preview: bool = False):
    """The grotesque renderer's own strokes for one resolved glyph."""
    from phene_type.build.driver import inject_renderer_params
    from phene_type.render import grotesque

    glyph = inject_renderer_params(result.resolved[name],
                                   genome_of(genome_name, preview), "grotesque")
    strokes = grotesque._build_strokes(glyph)
    grotesque._regulate_counters(glyph, strokes)
    return glyph, strokes


# ---------------------------------------------------------------------------
# drawing pieces
# ---------------------------------------------------------------------------

def metric_lines(svg: Svg, frame, view: View, x_from: float, x_to: float,
                 which=("ascender", "cap_height", "x_height", "baseline",
                        "descender")) -> dict[str, float]:
    ys = {}
    for key in which:
        y = view((0.0, float(getattr(frame, key))))[1]
        ys[key] = y
        svg.line((x_from, y), (x_to, y), "metric")
    return ys


METRIC_NAMES = {"ascender": "ascender", "cap_height": "cap height",
                "x_height": "x-height", "baseline": "baseline",
                "descender": "descender"}


def draw_skeleton(svg: Svg, glyph, view: View, *, faint: bool = False,
                  nodes: bool = True) -> None:
    cls = "centre-faint" if faint else "centre"
    for segment in glyph.segments:
        if segment.centerline:
            svg.path(cubic_path(segment.centerline, view), cls)
    if not nodes:
        return
    for terminal in sorted(glyph.terminals, key=lambda t: t.id):
        svg.circle(view(terminal.position), 3.0, "end")
    for junction in sorted(glyph.junctions, key=lambda j: j.id):
        svg.circle(view(junction.position), 3.2, "node")


def _point_on(cubics, t: float):
    """The point at parameter ``t`` in [0, 1] over a chain of cubics."""
    n = len(cubics)
    k = min(int(t * n), n - 1)
    u = t * n - k
    p0, p1, p2, p3 = cubics[k]
    a = (1 - u) ** 3
    b = 3 * (1 - u) ** 2 * u
    c = 3 * (1 - u) * u ** 2
    d = u ** 3
    return (a * p0[0] + b * p1[0] + c * p2[0] + d * p3[0],
            a * p0[1] + b * p1[1] + c * p2[1] + d * p3[1])


def part_labels(svg: Svg, glyph, view: View, hints: dict) -> None:
    """Each named part (the corpus edge id) once, with a short leader.

    ``hints`` is layout only: per edge id, where along it the leader starts
    and which way the label sits (dx, dy in figure units)."""
    by_parent: dict[str, list] = {}
    for segment in glyph.segments:
        if segment.centerline:
            by_parent.setdefault(segment.parent_edge, []).append(segment)
    for parent in sorted(by_parent):
        cubics = [c for s in by_parent[parent] for c in s.centerline]
        t, dx, dy = hints.get(parent, (0.5, 18.0, -18.0))
        anchor = view(_point_on(cubics, t))
        end = (anchor[0] + dx, anchor[1] + dy)
        svg.line(anchor, end, "leader")
        side = "start" if dx >= 0 else "end"
        tx = end[0] + (3 if dx >= 0 else -3)
        svg.text(tx, end[1] + 4, parent, "t-small mono", side)


def draw_rails(svg: Svg, strokes, view: View, *, samples: int = 48,
               rib_every: int = 4) -> None:
    for sid in sorted(strokes):
        stroke = strokes[sid]
        us = [i / samples for i in range(samples + 1)]
        left = [stroke.rail_point(u, "left") for u in us]
        right = [stroke.rail_point(u, "right") for u in us]
        for i in range(0, samples + 1, rib_every):
            svg.line(view(left[i]), view(right[i]), "rib")
        if not stroke.closed:
            svg.line(view(left[0]), view(right[0]), "rib")
            svg.line(view(left[-1]), view(right[-1]), "rib")
        svg.path(polyline(left, view), "rail")
        svg.path(polyline(right, view), "rail")


def draw_vectors(svg: Svg, glyph: FontGlyph, view: View) -> None:
    svg.path(glyph_path(glyph, view), "outline")
    handles: list[str] = []
    ons: list = []
    offs: list = []
    current = None
    for op, args in glyph.ops:
        if op == "moveTo":
            current = args[0]
            ons.append(current)
        elif op == "lineTo":
            current = args[0]
            ons.append(current)
        elif op == "curveTo":
            c1, c2, end = args
            handles.append(polyline([current, c1], view))
            handles.append(polyline([c2, end], view))
            offs.extend([c1, c2])
            ons.append(end)
            current = end
    svg.path("".join(handles), "handle")
    for p in offs:
        svg.circle(view(p), 1.7, "off")
    seen = set()
    for p in ons:
        key = (round(p[0], 3), round(p[1], 3))
        if key in seen:
            continue
        seen.add(key)
        svg.square(view(p), 1.9, "on")


ELLIPSIS = "…"


def yaml_excerpt(char: str, max_lines: int, max_chars: int) -> list[str]:
    """Real lines of the description: its head down to ``width:``, then its
    first ``edges:`` block -- comments dropped, long lines and the cut marked
    with an ellipsis."""
    path = next(p for p in sorted((REPO / "corpus").rglob("*.yaml"))
                if p.stem == char and p.parent.name in
                ("lowercase", "uppercase"))
    lines = [ln.rstrip() for ln in path.read_text(encoding="utf-8").splitlines()
             if ln.strip() and not ln.lstrip().startswith("#")]
    lines = [re.sub(r"\s+#.*$", "", ln) for ln in lines]
    head_end = next(i for i, ln in enumerate(lines) if ln.startswith("width:"))
    edges = next(i for i, ln in enumerate(lines) if ln.strip() == "edges:")
    picked = lines[:head_end + 1] + [ELLIPSIS] + lines[edges:]
    shown = [ln if len(ln) <= max_chars else ln[:max_chars - 1] + ELLIPSIS
             for ln in picked[:max_lines - 1]]
    if len(picked) > max_lines - 1:
        shown.append(ELLIPSIS)
    return shown


#: a ``dof()`` and a class table are ledger reads; ``$role.param`` is genome
_TOKEN = re.compile(r"(dof\([^)]*\)|\$classtables\.\w+|\$\w+\.\w+)")


def code_line(line: str) -> str:
    if line == ELLIPSIS:
        return f'<tspan class="muted">{ELLIPSIS}</tspan>'
    out = []
    for piece in _TOKEN.split(line):
        if not piece:
            continue
        if _TOKEN.fullmatch(piece):
            cls = "c-genome" if (piece.startswith("$")
                                 and not piece.startswith("$classtables")) \
                else "c-ledger"
            out.append(f'<tspan class="{cls}">{esc(piece)}</tspan>')
        else:
            out.append(esc(piece))
    return "".join(out).replace("  ", "  ")


def chip(svg: Svg, x: float, y: float, kind: str, label: str) -> float:
    """A coloured dot and a few words; returns the x after it."""
    cls = {"genome": "dot-genome", "ledger": "dot-ledger"}.get(kind, "dot-plain")
    svg.circle((x + 4, y - 4), 3.6, cls)
    svg.text(x + 12, y, label, "t-small muted")
    return x + 12 + 6.4 * len(label) + 14


# ---------------------------------------------------------------------------
# figure 1: the pipeline strip
# ---------------------------------------------------------------------------

#: layout only: per character, where each part's label leader starts on its
#: edge (0..1 along the edge's cubics) and the label's offset from there
PIPELINE_HINTS = {
    "a": {"stem": (0.4, 26, 0), "spur": (0.6, 14, 16),
          "hook": (0.3, -14, -22), "bowl": (0.36, -34, 10)},
    "R": {"stem": (0.18, -24, -10), "bowl": (0.45, 22, -12),
          "leg": (0.62, 24, 4)},
}
PIPELINE_CHARS = ("a", "R")


def pipeline_figure() -> str:
    result = build(GENOME, RENDERER, PIPELINE_CHARS)
    frame0 = result.resolved[PIPELINE_CHARS[0]].frame

    margin = 16.0
    scale = 0.25
    top_pad, bottom_pad = 18.0, 14.0
    row_h = (frame0.ascender - frame0.descender) * scale + top_pad + bottom_pad
    panel_w, gap, gutter = 172.0, 12.0, 70.0
    code_w = WIDTH - 2 * margin - 4 * panel_w - 3 * gap - gutter - 14.0
    code_x = margin
    x_first = code_x + code_w + 14.0 + gutter
    head_y = 28.0
    rows_y = 66.0
    line_h = 16.0
    legend_y = rows_y + len(PIPELINE_CHARS) * (row_h + gap) + 14
    height = legend_y + 14

    svg = Svg(WIDTH, height, "From description to font",
              f"Two characters, {' and '.join(PIPELINE_CHARS)}, followed "
              f"through the pipeline with genome {GENOME}, renderer "
              f"{RENDERER}: the number-free description, the "
              f"resolved skeleton on the metric lines, the stroke rails the "
              f"genome's weights give, the compiled outline's points and "
              f"handles, and the filled glyph.")

    heads = [
        (code_x, "description", [("plain", "corpus/, no numbers")]),
        (x_first, "skeleton", [("genome", "genome"), ("ledger", "ledger")]),
        (x_first + (panel_w + gap), "strokes", [("genome", "genome")]),
        (x_first + 2 * (panel_w + gap), "outline", [("plain", "renderer")]),
        (x_first + 3 * (panel_w + gap), "glyph", [("plain", "the OTF")]),
    ]
    for step, (x, title, chips) in enumerate(heads, start=1):
        # the step's number in a disc, so it reads as an order, not a count
        svg.circle((x + 10, head_y - 5), 10, "step")
        svg.text(x + 10, head_y - 0.5, str(step), "t-step", "middle")
        svg.text(x + 27, head_y, title, "t-head")
        cx = x
        for kind, label in chips:
            cx = chip(svg, cx, head_y + 20, kind, label)

    for row, char in enumerate(PIPELINE_CHARS):
        y_top = rows_y + row * (row_h + gap)
        resolved = result.resolved[char]
        frame = resolved.frame
        baseline_y = y_top + top_pad + frame0.ascender * scale

        # 1 -- the description as written
        svg.rect(code_x, y_top, code_w, row_h, "panel", 6)
        lines = yaml_excerpt(char, max_lines=int((row_h - 14) // line_h),
                             max_chars=int((code_w - 22) // 7.85))
        for i, ln in enumerate(lines):
            svg.text(code_x + 12, y_top + 22 + line_h * i, code_line(ln),
                     "t-code mono", raw=True)

        # the metric lines run unbroken under all four drawings
        x_end = x_first + 4 * panel_w + 3 * gap
        which = ("ascender", "cap_height", "x_height", "baseline", "descender")
        ys = metric_lines(svg, frame, View(0, baseline_y, scale),
                          x_first - 4, x_end, which)
        for key in which:
            # the ascender's label sits above its line, every other below
            # its own, so two close lines never share a label row
            label_y = ys[key] - 3 if key == "ascender" else ys[key] + 12
            svg.text(x_first - 10, label_y, METRIC_NAMES[key],
                     "t-small muted", "end")

        fg = font_glyph(result, char)
        width = frame.body_right - frame.body_left
        views = [View(x_first + i * (panel_w + gap)
                      + (panel_w - width * scale) / 2, baseline_y, scale)
                 for i in range(4)]

        draw_skeleton(svg, resolved, views[0])
        part_labels(svg, resolved, views[0], PIPELINE_HINTS.get(char, {}))

        _, strokes = strokes_of(result, char, GENOME)
        draw_skeleton(svg, resolved, views[1], faint=True, nodes=False)
        draw_rails(svg, strokes, views[1])

        draw_vectors(svg, fg, views[2])
        svg.path(glyph_path(fg, views[3]), "ink")

    # the legend: every mark the drawings use, once
    x = x_first
    y = legend_y
    svg.circle((x + 4, y - 4), 3.2, "node")
    svg.text(x + 12, y, "junction", "t-small muted")
    x += 84
    svg.circle((x + 4, y - 4), 3.0, "end")
    svg.text(x + 12, y, "stroke end", "t-small muted")
    x += 96
    svg.line((x, y - 4), (x + 18, y - 4), "rail")
    svg.text(x + 24, y, "stroke edge, from the weights", "t-small muted")
    x += 212
    svg.square((x + 4, y - 4), 2.2, "on")
    svg.text(x + 12, y, "on-curve", "t-small muted")
    x += 76
    svg.circle((x + 4, y - 4), 2.0, "off")
    svg.text(x + 12, y, "off-curve handle", "t-small muted")
    svg.text(code_x, y, f"genome {GENOME} · renderer {RENDERER}",
             "t-small muted")
    return svg.render()


# ---------------------------------------------------------------------------
# figure 2: one description, many styles
# ---------------------------------------------------------------------------

def styles_figure() -> str:
    cols, gap = 4, 14.0
    cell_w = (WIDTH - 32 - (cols - 1) * gap) / cols
    label_h = 30.0
    # one scale for every cell, set by the widest word
    words = []
    for label, name, preview, renderer in STYLES:
        result = build(name, renderer, WORD, preview)
        glyphs = [font_glyph(result, ch) for ch in WORD]
        words.append((label, name, preview, renderer, result, glyphs))
    frame = words[0][4].resolved[WORD[0]].frame
    widest = max(sum(g.advance for g in gl) for *_, gl in words)
    scale = min((cell_w - 24) / widest, 0.15)
    art_h = (frame.ascender - frame.descender) * scale
    cell_h = label_h + art_h + 26
    rows = math.ceil((len(STYLES) + 1) / cols)
    height = 16 + rows * cell_h + (rows - 1) * gap + 16

    svg = Svg(WIDTH, height, "One description, many styles",
              "The characters " + ", ".join(WORD) + " built from the same "
              "three descriptions by each shipped genome with the grotesque "
              "renderer, the slab serif preview with the serif renderer, and "
              "the monoline renderer. Each is drawn over the "
              "centrelines its own genome resolves.")

    for i, (label, name, preview, renderer, result, glyphs) in \
            enumerate(words):
        col, row = i % cols, i // cols
        x = 16 + col * (cell_w + gap)
        y = 16 + row * (cell_h + gap)
        svg.rect(x, y, cell_w, cell_h, "panel", 6)
        svg.text(x + 12, y + 22, label, "t-body", "start")
        svg.text(x + cell_w - 12, y + 22, renderer, "t-small muted", "end")
        total = sum(g.advance for g in glyphs)
        baseline = y + label_h + 8 + frame.ascender * scale
        pen = x + (cell_w - total * scale) / 2
        view = View(pen, baseline, scale)
        svg.line((x + 12, baseline), (x + cell_w - 12, baseline), "metric")
        advance = 0.0
        for ch, fg in zip(WORD, glyphs):
            svg.path(glyph_path(fg, view, dx=advance + fg.lsb_shift), "ink")
            shifted = View(view.x0 + (advance + fg.lsb_shift) * scale,
                           view.y0, scale)
            for segment in result.resolved[ch].segments:
                if segment.centerline:
                    svg.path(cubic_path(segment.centerline, shifted), "ghost")
            advance += fg.advance

    # the last cell says what the grid is
    i = len(words)
    col, row = i % cols, i // cols
    x = 16 + col * (cell_w + gap)
    y = 16 + row * (cell_h + gap)
    lines = [
        ("t-head", "One description each"),
        ("t-body muted", "R, a and g are three files in corpus/."),
        ("t-body muted", "A genome supplies every number a style"),
        ("t-body muted", "chooses; a renderer draws the strokes."),
        ("t-body muted", "The thin line in each is the centreline"),
        ("t-body muted", "that face's genome resolved."),
    ]
    for k, (cls, text) in enumerate(lines):
        svg.text(x + 12, y + 24 + k * 20 + (4 if k else 0), text, cls)
    return svg.render()


# ---------------------------------------------------------------------------
# figure 3: where a number comes from
# ---------------------------------------------------------------------------

def _population_row(measure: str) -> dict:
    blob = json.loads((REPO / "refdata" / "wide" / "verdicts.json")
                      .read_text(encoding="utf-8"))
    for row in blob:
        if row["measure"] == measure:
            return row
    raise SystemExit(f"no population row {measure}")


def _genome_source(measure: str, style_class: str) -> tuple[float, str]:
    """The population reading a generated genome dial took (the generator's
    own rule R0), and whose mean it is, in words."""
    import generate_genomes

    mean, why = generate_genomes.population()[measure].reading(style_class)
    row = _population_row(measure)
    if why.startswith(f"{style_class} class mean"):
        n = row["classes"][style_class]["n"]
        return mean, f"the mean of the {n} {style_class} fonts measured"
    return mean, f"the mean of all {row['n']} fonts measured"


def provenance_figure() -> str:
    import generate_genomes

    char = "a"
    genome = genome_of(GENOME)
    result = build(GENOME, RENDERER, (char,))
    resolved = result.resolved[char]
    frame = resolved.frame
    dials = {d.path: d for d in api.describe_genome(genome)}
    upm = float(dials["metrics.upm"].value)

    # --- the three numbers, each read and each checked against the drawing
    stem = float(dials["weights.stem"].value)
    if abs(resolved.style.stem_width - stem) > 1e-9:
        raise SystemExit("weights.stem is not the resolved stem width")
    stem_measure = dict(generate_genomes.WEIGHTS_PM)["stem"]
    stem_mean, stem_who = _genome_source(stem_measure, genome.style_class)
    if round(stem_mean * upm / 1000) != stem:
        raise SystemExit("weights.stem is not its population reading")

    xh = float(dials["metrics.x_height"].value)
    if abs(frame.x_height - xh) > 1e-9:
        raise SystemExit("metrics.x_height is not the frame's x-height")
    xh_measure = next(row for key, row, *_ in generate_genomes.METRICS
                      if key == "x_height")
    xh_mean, xh_who = _genome_source(xh_measure, genome.style_class)
    if round(xh_mean * upm) != xh:
        raise SystemExit("metrics.x_height is not its population reading")

    feature = "aperture_floor"
    ledger_key = corpus().bindings.get(feature).rows[""]
    observation = corpus().observations.get(ledger_key)
    if observation.kind != "neutral" or not observation.row_read:
        raise SystemExit(f"{ledger_key} is no longer a measured neutral")
    neutral = float(observation.value)
    delta = float(dials[f"tunables.{feature}"].value)
    floor_n = _population_row(ledger_key)["n"]
    terminal = next(t for t in resolved.terminals if t.id == "hook.end")
    tx, ty = terminal.position
    if abs(ty - (neutral + delta) * frame.x_height) > 0.01:
        raise SystemExit("the aperture floor drawn is not ledger + tunable")

    # --- layout
    scale = 0.62
    height = 468.0
    baseline_y = 392.0
    glyph_w = frame.body_right * scale
    glyph_left = 560.0 - glyph_w / 2
    view = View(glyph_left, baseline_y, scale)
    fg = font_glyph(result, char)
    _, strokes = strokes_of(result, char, GENOME)

    svg = Svg(WIDTH, height, "Where a number comes from",
              f"The lowercase {char} of genome {GENOME}, renderer {RENDERER}, "
              f"with three dimensions: the x-height and the stem "
              f"weight are genome values generated from population means; "
              f"the height of the aperture's floor is a ledger row, the "
              f"measured fonts' mean, plus the genome's tunable delta.")

    base = view((0, 0))[1]
    top = view((0, xh))[1]
    x_dim = 40.0
    right_end = glyph_left + glyph_w + 40
    for key, y in (("x_height", top), ("baseline", base)):
        svg.line((x_dim - 12, y), (right_end, y), "metric")
        svg.text(right_end + 6, y + 4, METRIC_NAMES[key], "t-small muted")

    svg.path(glyph_path(fg, view), "ink-soft")
    svg.path(glyph_path(fg, view), "outline")
    draw_skeleton(svg, resolved, view, faint=True, nodes=False)

    def arrow(a, b, cls):
        svg.line(a, b, cls)
        for p, q in ((a, b), (b, a)):
            ang = math.atan2(q[1] - p[1], q[0] - p[0])
            for side in (-1, 1):
                tip = (p[0] + 7 * math.cos(ang + side * 0.4),
                       p[1] + 7 * math.sin(ang + side * 0.4))
                svg.line(p, tip, cls)

    def block(x, y, kind, title, lines, anchor="start"):
        cls = "c-genome" if kind == "genome" else "c-ledger"
        svg.text(x, y, title, f"t-head {cls}", anchor)
        for k, ln in enumerate(lines):
            svg.text(x, y + 21 + 18 * k, ln, "t-body", anchor)

    # x-height: the far left, its words beside it
    arrow((x_dim, base), (x_dim, top), "dim-genome")
    block(x_dim + 16, top + 30, "genome", f"x-height  {num(xh, 0)}",
          ["genome  metrics.x_height, generated from",
           f"{xh_measure}  {xh_mean:.4f} em,",
           xh_who + ";",
           f"{xh_mean:.4f} × {num(upm, 0)} units, rounded"])

    # the aperture's floor: the hook's end, measured from the baseline
    end = view((tx, ty))
    a_dim = end[0] - 46
    svg.line(end, (a_dim - 6, end[1]), "ext")
    arrow((a_dim, base), (a_dim, end[1]), "dim-ledger")
    svg.circle(end, 3.2, "node")
    block(a_dim - 16, base - 112, "ledger", f"aperture floor  {num(ty, 1)}",
          [f"ledger  {ledger_key}",
           f"{neutral:.3f} × x-height, the mean of {floor_n} fonts measured,",
           f"plus genome  tunables.{feature}  {delta:+.3f}:",
           f"({neutral:.3f} {'+' if delta >= 0 else '-'} {abs(delta):.3f}) "
           f"× {num(xh, 0)} = {num(ty, 1)}"], anchor="end")

    # the stem: across its upper run, between the hook and the bowl
    segment_id = next(sid for sid in sorted(strokes)
                      if strokes[sid].segment.parent_edge == "stem"
                      and strokes[sid].segment.start == "stem.top")
    stroke = strokes[segment_id]
    lo, hi = sorted((stroke.rail_point(0.5, "left"),
                     stroke.rail_point(0.5, "right")))
    if abs((hi[0] - lo[0]) - stem) > 0.5:
        raise SystemExit("the stem rails are not weights.stem apart")
    left, right = view(lo), view(hi)
    arrow(left, right, "dim-genome")
    sx = right_end + 76
    svg.line((right[0] + 4, right[1]), (sx - 10, right[1]), "leader")
    block(sx, right[1] - 12, "genome", f"stem  {num(stem, 0)}",
          ["genome  weights.stem, generated from",
           f"{stem_measure}  {stem_mean:.1f} per mille,",
           stem_who + ";",
           f"{stem_mean:.1f} × {num(upm, 0)} / 1000 units, rounded"])

    # what the colours mean
    y = height - 14
    svg.circle((x_dim + 4, y - 4), 3.6, "dot-genome")
    svg.text(x_dim + 14, y, "genome: a number the style chooses, generated from "
             "the population or overridden with a stated reason",
             "t-small muted")
    svg.circle((x_dim + 664, y - 4), 3.6, "dot-ledger")
    svg.text(x_dim + 674, y, "ledger: a measured fact a description reads "
             "through dof(…)", "t-small muted")
    svg.text(WIDTH - 16, 22, f"genome {GENOME} · renderer {RENDERER} · "
             f"units of a {num(upm, 0)}-unit em",
             "t-small muted", "end")
    return svg.render()


# ---------------------------------------------------------------------------
# figure 4: the type specimen
# ---------------------------------------------------------------------------

#: the specimen's blocks: (genome, preview, renderer), in reading order
SPECIMEN = (
    ("neutral-grotesque", False, "grotesque"),
    ("humanist", False, "grotesque"),
    ("serif-slab", True, "serif"),
    ("demo-contrast", False, "grotesque"),
    ("test-single-storey", False, "grotesque"),
    ("test-double-storey", False, "grotesque"),
)

#: the lines each block sets: (text, the largest em in figure units); every
#: block sets each line at one size, the size the widest style's line fits.
#: The second line is a pangram, so with the third every letter is set once
#: in each case; a separate lowercase alphabet would add a sixth of the
#: file's size and nothing a reader cannot already find.
SPECIMEN_LINES = (
    ("Handgloves", 84.0),
    ("Sphinx of black quartz, judge my vow.", 26.0),
    ("ABCDEFGHIJKLMNOPQRSTUVWXYZ", 22.0),
    ("0123456789 & ? ! @ ( ) “ ” %", 22.0),
)


def full_build(name: str, renderer: str, preview: bool = False):
    """Every character, so the kerning is the font's whole table."""
    key = (name, preview, renderer, None)
    if key not in _BUILDS:
        _BUILDS[key] = api.build(corpus(), genome_of(name, preview),
                                 renderer=renderer, seed=SEED, epoch=0)
    return _BUILDS[key]


def set_line(result, text: str) -> tuple[list[tuple[str, int]], int]:
    """``text`` set as the font sets it: each glyph's pen position and the
    run's advance, in font units.

    The specimen sign-off sheet's rule (``tools/specimen_signoff.py``): the
    compiled font's own advance widths, and between two glyphs the build's
    own kern, the value its GPOS table applies; a space is the font's space
    glyph and kerns with nothing.  Advances and kerns are whole units, so the
    positions are integers."""
    cmap = result.font.getBestCmap()
    hmtx = result.font["hmtx"]
    placed: list[tuple[str, int]] = []
    pen, previous = 0, None
    for char in text:
        name = cmap[ord(char)]
        if char == " ":
            pen += int(hmtx[name][0])
            previous = None
            continue
        if previous is not None:
            pen += int(result.kerning.kern(previous, name))
        placed.append((name, pen))
        pen += int(hmtx[name][0])
        previous = name
    return placed, pen


def run_path(result, placed) -> str:
    """One path for a set line, in font units (y up), relative commands.

    The compiled outlines are whole units (checked), so every number written
    is an integer: the path is exact, and the figure's scale sits in the
    element's transform."""
    glyph_set = result.font.getGlyphSet()
    out: list[str] = []
    cur = None                      # the current point
    start = None                    # the open subpath's first point

    def ints(p, dx):
        x, y = p[0] + dx, p[1]
        if x != int(x) or y != int(y):
            raise SystemExit("a compiled outline is off the unit grid")
        return int(x), int(y)

    def rel(points):
        return " ".join(f"{x - cur[0]} {y - cur[1]}" for x, y in points)

    for name, dx in placed:
        pen = RecordingPen()
        glyph_set[name].draw(pen)
        for op, args in pen.value:
            pts = [ints(p, dx) for p in args]
            if op == "moveTo":
                out.append(f"M{pts[0][0]} {pts[0][1]}" if cur is None
                           else "m" + rel(pts))
                cur = start = pts[0]
            elif op == "lineTo":
                out.append("l" + rel(pts))
                cur = pts[-1]
            elif op == "curveTo":
                body = []
                for k in range(0, len(pts), 3):
                    body.append(rel(pts[k:k + 3]))
                    cur = pts[k + 2]
                out.append("c" + " ".join(body))
            elif op in ("closePath", "endPath"):
                out.append("z")
                cur = start
            else:
                raise SystemExit(f"{name}: unexpected outline op {op}")
    # a relative number that starts with a minus needs no separator
    return re.sub(r" -", "-", "".join(out))


#: the showcase renderers' blocks: (genome, preview, renderer).  One genome
#: under every renderer of the showcase tier, so what differs between the
#: blocks is the renderer alone.
SHOWCASE = tuple((GENOME, False, renderer)
                 for renderer in ("broadnib", "handdrawn", "inline",
                                  "stencil"))

#: two lines a block: the display word, where a style shows, and the pangram
SHOWCASE_LINES = SPECIMEN_LINES[:2]


def specimen_figure() -> str:
    names = ", ".join(name + (" (a preview)" if preview else "")
                      for name, preview, _ in SPECIMEN)
    return _set_blocks(
        SPECIMEN, SPECIMEN_LINES, "Specimen",
        f"Set text in each style the release builds: {names}, the "
        f"sans by the grotesque renderer and the slab by the serif "
        "renderer. Each block sets "
        + "; ".join(f"'{text}'" for text, _ in SPECIMEN_LINES)
        + " from the compiled font's own outlines, advance widths and "
        "kerning.",
        lambda name, preview, renderer: (
            name + ("  (preview)" if preview else ""), renderer))


def showcase_figure() -> str:
    renderers = ", ".join(renderer for _, _, renderer in SHOWCASE)
    return _set_blocks(
        SHOWCASE, SHOWCASE_LINES, "One style, four showcase renderers",
        f"The genome {GENOME} drawn by the four showcase renderers, "
        f"{renderers}: the same descriptions and the same style file, "
        "and only the renderer differs. Each block sets "
        + "; ".join(f"'{text}'" for text, _ in SHOWCASE_LINES)
        + " from the compiled font's own outlines, advance widths and "
        "kerning.",
        lambda name, preview, renderer: (renderer, name))


def _set_blocks(spec, lines, title: str, description: str, label) -> str:
    """A grid of blocks, each a build setting ``lines``; ``label`` gives a
    block's left and right captions."""
    margin, gap, cols = 16.0, 14.0, 2
    cell_w = (WIDTH - 2 * margin - (cols - 1) * gap) / cols
    pad = 20.0
    inner = cell_w - 2 * pad
    blocks = [(name, preview, renderer, full_build(name, renderer, preview))
              for name, preview, renderer in spec]
    upm = int(blocks[0][3].font["head"].unitsPerEm)
    if any(int(r.font["head"].unitsPerEm) != upm for *_, r in blocks):
        raise SystemExit("the specimen's fonts differ in units per em")

    # one size per line across all blocks: the largest that fits the widest
    # style's run, in whole thousandths of a figure unit per font unit
    sets = [[set_line(r, text) for text, _ in lines]
            for *_, r in blocks]
    scales = []
    for k, (_, largest) in enumerate(lines):
        widest = max(block[k][1] for block in sets)
        fit = min(largest * 1000 // upm, inner * 1000 // widest)
        scales.append(int(fit))                       # thousandths

    # the baselines, from the em of each line (layout, not a metric)
    label_h = 38.0
    # each step clears the line above's descenders and this line's capitals
    baselines = []
    y = label_h
    previous = 0.0
    for k, milli in enumerate(scales):
        em = milli * upm / 1000
        y += em * 0.80 if k == 0 else previous * 0.26 + em * 1.05
        baselines.append(y)
        previous = em
    cell_h = baselines[-1] + 24.0
    rows = math.ceil(len(blocks) / cols)
    height = margin + rows * cell_h + (rows - 1) * gap + margin

    svg = Svg(WIDTH, height, title, description)

    for i, (name, preview, renderer, result) in enumerate(blocks):
        col, row = i % cols, i // cols
        x = margin + col * (cell_w + gap)
        top = margin + row * (cell_h + gap)
        svg.rect(x, top, cell_w, cell_h, "panel", 6)
        left, right = label(name, preview, renderer)
        svg.text(x + pad, top + 26, left, "t-body")
        svg.text(x + cell_w - pad, top + 26, right, "t-small muted", "end")
        for k, milli in enumerate(scales):
            placed, _ = sets[i][k]
            s = num(milli / 1000, 3)
            svg.add(f'<path class="ink" transform="matrix({s} 0 0 -{s} '
                    f'{num(x + pad)} {num(top + baselines[k])})" '
                    f'd="{run_path(result, placed)}"/>')
    return svg.render()


# ---------------------------------------------------------------------------

FIGURES = {
    "pipeline.svg": pipeline_figure,
    "styles.svg": styles_figure,
    "provenance.svg": provenance_figure,
    "specimen.svg": specimen_figure,
    "showcase.svg": showcase_figure,
}


def generate() -> dict[str, str]:
    out: dict[str, str] = {}
    for name in sorted(FIGURES):
        text = FIGURES[name]()
        stem = name.removesuffix(".svg")
        out[f"{stem}-light.svg"] = themed(text, dark=False)
        out[f"{stem}-dark.svg"] = themed(text, dark=True)
    return out


_DARK_OPEN = "@media (prefers-color-scheme:dark){"


def themed(text: str, *, dark: bool) -> str:
    """One figure with a fixed palette, light or dark.

    A figure is drawn once with its dark colours under a media query, and
    written twice with the query resolved: an SVG shown as an image answers
    ``prefers-color-scheme`` from the browser or the system, not from the
    page's own theme, so one file with the query in it can come out light on
    a dark page.  The README picks the file with ``<picture>``.
    """
    start = text.index(_DARK_OPEN)
    end = text.index("}}</style>", start)
    overrides = text[start + len(_DARK_OPEN):end + 1]
    return text[:start] + (overrides if dark else "") + text[end + 2:]


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--check", action="store_true",
                        help="fail if a tracked figure differs from a fresh run")
    parser.add_argument("--out", type=Path, default=OUT,
                        help="where to write (default docs/figures/)")
    args = parser.parse_args(argv)
    figures = generate()
    if args.check:
        stale = []
        for name, text in figures.items():
            path = args.out / name
            if not path.exists() or path.read_text(encoding="utf-8") != text:
                stale.append(name)
        for name in stale:
            print(f"DIFFERS  {name}")
        if stale:
            print("regenerate with: python tools/readme_figures.py")
            return 1
        print(f"IDENTICAL  {len(figures)} figures")
        return 0
    args.out.mkdir(parents=True, exist_ok=True)
    for name, text in figures.items():
        (args.out / name).write_text(text, encoding="utf-8")
        print(f"wrote {name}  ({len(text.encode('utf-8')) // 1024} KB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
