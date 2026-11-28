"""Specimen sheets — the human-review layer (TEST-PLAN §g).

Three of the seven artifacts:

* ``glyphset.png`` (§g 1) — every built glyph on one labelled strip with the
  metric lines and the overshoot bands drawn across it, so a wrong x-height, a
  missing overshoot or a glyph hanging out of its body box is visible rather
  than inferred;
* ``junctions.png`` (§g 3) — a close-up of every junction with the 1.5-stem
  probe window drawn and its ink coverage printed;
* ``skeleton.png`` (§g 7) — the resolved centerlines with junctions coloured by
  kind, terminals as outward arrows and counter mouth chords dashed: the
  debugging view of the resolver and the substrate for TEST-PLAN §f2's
  skeleton measurements.

Two more:

* ``compare-<glyph>.png`` (§g 2; an uppercase character is followed by
  ``_``, the UFO file-name rule, so ``U`` and ``u`` are two files) — ours beside each face of the fit set (one
  panel per ROLE the selection rule filled) at matched x-height plus the
  overlay heatmap, with soft IoU and HD95 printed;
* ``waterfall.png`` (§g 5) — the built letters at 8 px to 72 px.

And the last two of the seven:

* ``spacing.png`` (§g 4) — §c's strings shaped from the compiled OTF with a
  literal bar drawn across every pair gap, its deviation from the
  best-matching reference design printed under it, and the same strings set in
  each reference below for comparison;
* ``texture.png`` (§g 6) — a paragraph block in ours and in each reference at
  equal x-height and equal line length, which is the only view in which a
  spacing error that every per-pair number passes still shows up.

The junction sheet prints TEST-PLAN §b's *normative* ratio, straight from
:mod:`phene_type.evaluate.junctions`, so the sheet and the gate cannot disagree.

Everything renders through :mod:`phene_type.evaluate.raster`, so the sheets show
exactly the outlines the compiler receives.
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Mapping, Sequence

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from phene_type.evaluate.raster import rasterize_contours
from phene_type.model.description import Genome
from phene_type.model.resolved import ResolvedGlyph
from phene_type.render.base import Contour

__all__ = [
    "reference_files",
    "compare_sheet",
    "glyphset_sheet",
    "junctions_sheet",
    "load_references",
    "skeleton_sheet",
    "spacing_sheet",
    "texture_sheet",
    "waterfall_sheet",
    "write_all",
]

#: x-height in pixels on the glyph-set sheet.
_GLYPHSET_XHEIGHT_PX = 150
#: Side of one junction close-up tile, in pixels.  TEST-PLAN §g 3 asks for
#: "8×"; the tile shows 3.2 stem widths across, which at a 150 px x-height
#: specimen scale is a little over eight times life size.
_JUNCTION_TILE_PX = 300
#: TEST-PLAN §b probe window: a square of this many stem widths.
_WINDOW_STEMS = 1.5
_MARGIN = 28
_BG = 255
_GRID = (205, 205, 205)
_METRIC = (150, 150, 150)
_ACCENT = (200, 60, 60)
_TEXT = (40, 40, 40)

#: §g 4 / §g 6 palette: a gap bar inside tolerance, and one outside it.
_GOOD = (60, 140, 90)
_WARN = (200, 120, 40)
_BAD = (200, 60, 60)

_NODE_COLOUR = {
    "branch": (214, 39, 40), "tee": (255, 127, 14), "joint": (148, 103, 189),
    "tangent": (44, 160, 44), "cross": (140, 86, 75),
    "apex": (23, 190, 207), "vertex": (188, 189, 34),
}



def compare_filename_stem(name: str) -> str:
    """A glyph name made safe for a case-insensitive file system.

    ``compare-U.png`` and ``compare-u.png`` are one file on macOS's and
    Windows' default volumes, so one of each cap/lowercase pair overwrote the
    other.  The fix is the UFO specification's own rule for glyph file names:
    every uppercase character is followed by an underscore (``U`` -> ``U_``),
    which no lowercase name can produce.  A rule on characters, never a list
    of letters.
    """
    return "".join(f"{c}_" if c.isupper() else c for c in name)

def _font(size: int) -> ImageFont.FreeTypeFont:
    """Pillow's bundled default face, so sheets look the same everywhere."""
    return ImageFont.load_default(size=size)


def _ink_image(contours: Sequence[Contour], *, width: int, height: int,
               scale: float, tx: float, ty: float) -> Image.Image:
    """Black ink on white, rasterized from contours at ``scale`` px per unit."""
    if not contours:
        return Image.new("L", (max(width, 1), max(height, 1)), _BG)
    coverage = rasterize_contours(contours, width=max(width, 1),
                                 height=max(height, 1), sx=scale, sy=scale,
                                 tx=tx, ty=ty)
    return Image.fromarray(((1.0 - coverage) * 255).astype(np.uint8), mode="L")


# ---------------------------------------------------------------------------
# §g 1: the glyph set
# ---------------------------------------------------------------------------

def glyphset_sheet(resolved: Mapping[str, ResolvedGlyph],
                   outlines: Mapping[str, tuple[Contour, ...]], *,
                   title: str = "") -> Image.Image:
    """All glyphs on one strip with metric lines and overshoot bands."""
    names = [name for name in sorted(resolved) if outlines.get(name)]
    if not names:
        names = sorted(resolved)
    frame = resolved[names[0]].frame
    scale = _GLYPHSET_XHEIGHT_PX / frame.x_height
    top = max(frame.ascender, frame.x_height + frame.overshoot)
    bottom = min(frame.descender, -frame.overshoot)
    height = int(math.ceil((top - bottom) * scale)) + 2 * _MARGIN + 34
    gap = int(0.12 * _GLYPHSET_XHEIGHT_PX)

    cells: list[tuple[str, Image.Image, int]] = []
    for name in names:
        glyph = resolved[name]
        body = glyph.frame.body_right - glyph.frame.body_left
        cell_width = int(math.ceil(body * scale)) + gap
        image = _ink_image(outlines.get(name, ()), width=cell_width,
                           height=height, scale=scale,
                           tx=gap / 2.0, ty=-bottom * scale + _MARGIN)
        cells.append((name, image, cell_width))

    width = sum(cell[2] for cell in cells) + 2 * _MARGIN
    sheet = Image.new("RGB", (width, height), (_BG, _BG, _BG))
    x = _MARGIN
    for _, image, cell_width in cells:
        sheet.paste(image.convert("RGB"), (x, 0))
        x += cell_width

    draw = ImageDraw.Draw(sheet)

    def row(y: float) -> float:
        return height - (_MARGIN + (y - bottom) * scale)

    lines = [("baseline", 0.0, _METRIC), ("x-height", frame.x_height, _METRIC),
             ("cap", frame.cap_height, _GRID), ("asc", frame.ascender, _GRID),
             ("desc", frame.descender, _GRID)]
    # metrics that coincide (this genome's ascender *is* its cap height) would
    # otherwise print their labels on top of each other
    merged: dict[int, tuple[list[str], tuple[int, int, int]]] = {}
    for label, y, colour in lines:
        key = int(round(row(y)))
        names, existing = merged.get(key, ([], colour))
        merged[key] = (names + [label], existing)
        draw.line([(0, row(y)), (width, row(y))], fill=colour, width=1)
    for y in (frame.x_height + frame.overshoot, -frame.overshoot):
        draw.line([(0, row(y)), (width, row(y))], fill=(215, 175, 175), width=1)
    merged.setdefault(int(round(row(frame.x_height + frame.overshoot))),
                      (["overshoot"], (215, 175, 175)))
    placed: list[int] = []
    for key in sorted(merged):
        names, colour = merged[key]
        y = key - 15
        while any(abs(y - other) < 14 for other in placed):
            y += 14
        placed.append(y)
        draw.text((4, y), " = ".join(names), fill=colour, font=_font(13))

    x = _MARGIN
    label_font = _font(18)
    for name, _, cell_width in cells:
        left = x + gap / 2.0
        right = left + (resolved[name].frame.body_right
                        - resolved[name].frame.body_left) * scale
        for edge in (left, right):
            draw.line([(edge, row(bottom)), (edge, row(top))], fill=_GRID, width=1)
        draw.text((left, height - 26), name, fill=_TEXT, font=label_font)
        x += cell_width
    if title:
        draw.text((_MARGIN, 6), title, fill=_TEXT, font=_font(15))
    return sheet


# ---------------------------------------------------------------------------
# §g 3: junction close-ups
# ---------------------------------------------------------------------------

def _window_coverage(contours: Sequence[Contour], centre: tuple[float, float],
                     side: float) -> float:
    """Mean ink coverage of a square window centred on ``centre``."""
    pixels = 48
    scale = pixels / side
    coverage = rasterize_contours(
        contours, width=pixels, height=pixels, sx=scale, sy=scale,
        tx=-(centre[0] - side / 2.0) * scale,
        ty=-(centre[1] - side / 2.0) * scale)
    return float(coverage.mean())


def junctions_sheet(resolved: Mapping[str, ResolvedGlyph],
                    outlines: Mapping[str, tuple[Contour, ...]],
                    stem: float, *, title: str = "") -> Image.Image:
    """TEST-PLAN §g 3: every junction at 8×, with its §b window and ratio.

    The numbers are the normative ones — :mod:`phene_type.evaluate.junctions`
    computes them, so the sheet and the gate cannot disagree — and a junction
    at or above the measured naive-union signature (1.30) is ringed, as §g 3
    asks.
    """
    from phene_type.evaluate import junctions as probe

    measurements = probe.measure_all(resolved, outlines, stem)
    side = probe.WINDOW_STEMS * stem
    view = 3.2 * stem  # font units shown around the junction
    tile = _JUNCTION_TILE_PX
    scale = tile / view
    label_height = 70
    columns = max(1, min(6, len(measurements)))
    rows = int(math.ceil(len(measurements) / columns)) if measurements else 1
    width = columns * (tile + _MARGIN) + _MARGIN
    height = rows * (tile + label_height) + 2 * _MARGIN
    sheet = Image.new("RGB", (width, height), (_BG, _BG, _BG))
    draw = ImageDraw.Draw(sheet)
    small = _font(13)

    for index, entry in enumerate(measurements):
        column, row = index % columns, index // columns
        x0 = _MARGIN + column * (tile + _MARGIN)
        y0 = _MARGIN + row * (tile + label_height)
        cx, cy = entry.position
        image = _ink_image(
            outlines[entry.glyph], width=tile, height=tile, scale=scale,
            tx=-(cx - view / 2.0) * scale, ty=-(cy - view / 2.0) * scale)
        sheet.paste(image.convert("RGB"), (x0, y0))
        half = side / 2.0 * scale
        centre = (x0 + tile / 2.0, y0 + tile / 2.0)
        box = [centre[0] - half, centre[1] - half,
               centre[0] + half, centre[1] + half]
        if entry.half_window:                 # §b's short-stroke half window
            box[1 if entry.position[1] else 3] = centre[1]
        draw.rectangle(box, outline=_ACCENT, width=2)
        colour = _NODE_COLOUR.get(entry.kind, _TEXT)
        draw.ellipse([centre[0] - 3, centre[1] - 3, centre[0] + 3, centre[1] + 3],
                     fill=colour)
        draw.rectangle([x0, y0, x0 + tile - 1, y0 + tile - 1], outline=_GRID)
        if entry.naive_signature:
            draw.ellipse([centre[0] - half - 8, centre[1] - half - 8,
                          centre[0] + half + 8, centre[1] + half + 8],
                         outline=_ACCENT, width=4)
        draw.text((x0, y0 + tile + 4),
                  f"{entry.glyph}.{entry.junction} ({entry.kind})",
                  fill=_TEXT, font=small)
        draw.text((x0, y0 + tile + 20),
                  f"window {entry.coverage:.3f} / stroke {entry.reference:.3f}",
                  fill=_TEXT, font=small)
        low, high = entry.band
        draw.text((x0, y0 + tile + 36),
                  f"ratio {entry.ratio:.3f}  band {low}-{high}",
                  fill=(_TEXT if entry.passed else _ACCENT), font=small)
        draw.text((x0, y0 + tile + 52),
                  "PASS" if entry.passed else entry.why(),
                  fill=(_TEXT if entry.passed else _ACCENT), font=small)
    if title:
        draw.text((_MARGIN, 6), title, fill=_TEXT, font=_font(15))
    return sheet


# ---------------------------------------------------------------------------
# §g 2: ours vs the fit set, with the overlay heatmap
# ---------------------------------------------------------------------------

#: x-height in pixels on a compare sheet's panels.
_COMPARE_XHEIGHT_PX = 200


def reference_files(directory: Path | str = "refdata"
                    ) -> "list[tuple[str, Path, Mapping[str, str]]]":
    """``[(role, path, loader options)]`` — the fit set, by ROLE.

    The faces TEST-PLAN §a/§b/§c score against are not named here and are not
    named anywhere in this package: they are whatever
    :func:`phene_type.evaluate.subsets.reference_roles` returns for the
    replication subset, which the selection rule recomputes from the
    population every time it is asked.  A role
    whose file is not on this machine is simply one fewer column, which is
    what a clean clone with no fonts gets.
    """
    from phene_type.evaluate import subsets

    try:
        roles = subsets.reference_roles(refdata=directory)
    except (subsets.MissingEmbedding, subsets.MissingFaces, FileNotFoundError):
        return []
    return [(role, path, {"family": family} if family else {})
            for role, path, _klass, family in roles]


def load_references(directory: Path | str = "refdata") -> "list[tuple[str, object]]":
    """Open every fit-set face present under ``directory``, in role order."""
    from phene_type.evaluate.raster import load_font

    out: list[tuple[str, object]] = []
    for label, path, options in reference_files(directory):
        if not path.exists():
            continue
        try:
            out.append((label, load_font(path, label=label, **options)))
        except Exception:            # pragma: no cover - a damaged local file
            continue
    return out


def _panel(coverage: np.ndarray, colour: tuple[int, int, int] = (0, 0, 0)
           ) -> Image.Image:
    """One grayscale coverage array as an RGB image on white."""
    height, width = coverage.shape
    canvas = np.ones((max(height, 1), max(width, 1), 3), dtype=np.float64)
    for channel in range(3):
        canvas[:, :, channel] -= coverage * (1.0 - colour[channel] / 255.0)
    return Image.fromarray((canvas * 255).clip(0, 255).astype(np.uint8), "RGB")


def compare_sheet(ours, references: Sequence[tuple[str, object]], *,
                  x_height_px: int = _COMPARE_XHEIGHT_PX, title: str = ""
                  ) -> tuple[Image.Image, dict]:
    """TEST-PLAN §g 2: ours, each fit-set role, and an overlay heatmap.

    The overlay is against the **best-matching** reference — the one §a scores
    against — and prints that pair's soft IoU and HD95.  Ink only we have is
    red, ink only the reference has is blue, agreement is black, exactly as §g
    specifies, so a proportion error and a shape error look different at a
    glance.
    """
    from phene_type.evaluate.raster import rasterize_shape
    from phene_type.evaluate.shape import aligned_coverage, compare_glyphs

    scores: dict[str, object] = {"glyph": ours.name}
    panels: list[tuple[str, Image.Image]] = []
    ours_raster = rasterize_shape(ours, x_height_px=x_height_px)
    panels.append(("phene-type", _panel(ours_raster.coverage)))

    best: tuple[str, object, object] | None = None
    per_reference: dict[str, dict[str, float]] = {}
    # references are keyed by character; a corpus glyph name is not always one
    character = ours.name if len(ours.name) == 1 else None
    for label, font in references:
        if character is None:
            break
        try:
            shape = font.shape(character)          # type: ignore[attr-defined]
        except KeyError:                            # pragma: no cover
            continue
        comparison = compare_glyphs(ours, shape, x_height_px=x_height_px)
        per_reference[label] = {
            "iou": comparison.iou,
            "iou_width_normalized": comparison.iou_width_normalized,
            "hd95": comparison.hd95,
            "hd_max": comparison.hd_max,
            "ink_width_ratio": comparison.ink_width_ratio,
        }
        panels.append((label, _panel(
            rasterize_shape(shape, x_height_px=x_height_px).coverage)))
        if best is None or comparison.iou > best[2].iou:   # type: ignore[union-attr]
            best = (label, shape, comparison)
    scores["references"] = per_reference

    overlay: Image.Image | None = None
    if best is not None:
        label, shape, comparison = best
        mine, theirs = aligned_coverage(
            ours_raster, rasterize_shape(shape, x_height_px=x_height_px))
        height, width = mine.shape
        canvas = np.ones((height, width, 3), dtype=np.float64)
        agree = np.minimum(mine, theirs)
        canvas[:, :, 0] -= agree + (theirs - agree)     # blue keeps its blue
        canvas[:, :, 1] -= agree + (theirs - agree) + (mine - agree)
        canvas[:, :, 2] -= agree + (mine - agree)
        overlay = Image.fromarray(
            (canvas * 255).clip(0, 255).astype(np.uint8), "RGB")
        scores["best"] = label
        scores["iou"] = comparison.iou
        scores["hd95"] = comparison.hd95
        scores["hd_max"] = comparison.hd_max
        scores["iou_width_normalized"] = comparison.iou_width_normalized

    label_height = 26
    cell_w = max(image.width for _, image in panels) + 16
    cell_h = max(image.height for _, image in panels) + label_height
    columns = len(panels) + (1 if overlay is not None else 0)
    width = columns * cell_w + 2 * _MARGIN + 190   # room for the overlay's caption
    height = max(cell_h, (overlay.height + label_height) if overlay else 0) \
        + 2 * _MARGIN + 20
    sheet = Image.new("RGB", (width, height), (_BG, _BG, _BG))
    draw = ImageDraw.Draw(sheet)
    small = _font(14)
    x = _MARGIN
    for name, image in panels:
        sheet.paste(image, (x + 8, _MARGIN + 20 + (cell_h - label_height
                                                   - image.height)))
        draw.text((x + 8, height - _MARGIN - 14), name, fill=_TEXT, font=small)
        x += cell_w
    if overlay is not None:
        sheet.paste(overlay, (x + 8, _MARGIN + 20 + (cell_h - label_height
                                                     - overlay.height)))
        draw.text((x + 8, height - _MARGIN - 14),
                  f"overlay vs {scores['best']}  IoU {scores['iou']:.3f}  "
                  f"HD95 {scores['hd95']:.4f}x", fill=_ACCENT, font=small)
    if title:
        draw.text((_MARGIN, 6), title, fill=_TEXT, font=_font(15))
    return sheet, scores


# ---------------------------------------------------------------------------
# §g 5: the waterfall
# ---------------------------------------------------------------------------

#: TEST-PLAN §g 5's sizes, in px per em.
WATERFALL_SIZES = (8, 10, 12, 14, 18, 24, 36, 72)
#: Provisional letter gap and word space, in em.  Only the waterfall uses
#: them, and only to be readable.
_LETTER_GAP = 0.09
_WORD_SPACE = 0.24


def waterfall_sheet(resolved: Mapping[str, ResolvedGlyph],
                    outlines: Mapping[str, tuple[Contour, ...]], *,
                    sizes: Sequence[int] = WATERFALL_SIZES,
                    title: str = "") -> Image.Image:
    """TEST-PLAN §g 5: a pangram-ish string of the built letters, 8 px to 72 px.

    The string is assembled from whatever letters the corpus currently has —
    the point of the sheet is the *texture* at reading sizes, so it must not
    wait for a-z — and is laid out on the provisional body advances rather
    than the spacing engine's.
    """
    frame = next(iter(resolved.values())).frame
    available = [name for name in sorted(resolved) if outlines.get(name)]
    if not available:
        return Image.new("RGB", (200, 60), (_BG, _BG, _BG))
    words = _pangram_words(available)
    margin = 24
    line_gap = 10
    rows: list[tuple[int, Image.Image]] = []
    for size in sizes:
        scale = size / frame.upm
        advance = sum(_advance_of(resolved, name, scale, size)
                      for name in words) + margin
        top = max(frame.ascender, frame.x_height + frame.overshoot) * scale
        bottom = min(frame.descender, -frame.overshoot) * scale
        height = int(math.ceil(top - bottom)) + 2
        image = Image.new("L", (int(math.ceil(advance)) + margin, height), _BG)
        pen = float(margin)
        for name in words:
            if name == " ":
                pen += _WORD_SPACE * size
                continue
            glyph = resolved[name]
            body = glyph.frame.body_right - glyph.frame.body_left
            cell = int(math.ceil(body * scale)) + 2
            if outlines.get(name):
                tile = _ink_image(outlines[name], width=cell, height=height,
                                  scale=scale, tx=1.0, ty=-bottom + 1.0)
                image.paste(
                    Image.fromarray(
                        np.minimum(np.asarray(tile, dtype=np.uint8),
                                   np.asarray(image.crop(
                                       (int(pen), 0, int(pen) + cell, height)),
                                       dtype=np.uint8))),
                    (int(pen), 0))
            pen += body * scale + _LETTER_GAP * size
        rows.append((size, image.convert("RGB")))

    width = max(image.width for _, image in rows) + 2 * margin + 40
    height = sum(image.height + line_gap for _, image in rows) + 2 * margin
    sheet = Image.new("RGB", (width, height), (_BG, _BG, _BG))
    draw = ImageDraw.Draw(sheet)
    y = margin
    for size, image in rows:
        draw.text((8, y + image.height / 2 - 7), f"{size}px", fill=_METRIC,
                  font=_font(12))
        sheet.paste(image, (40 + margin, y))
        y += image.height + line_gap
    if title:
        draw.text((_MARGIN, 6), title, fill=_TEXT, font=_font(15))
    return sheet


def _advance_of(resolved, name: str, scale: float, size: float) -> float:
    """Provisional advance of one waterfall cell, in pixels."""
    if name == " ":
        return _WORD_SPACE * size
    glyph = resolved[name]
    return (glyph.frame.body_right - glyph.frame.body_left) * scale \
        + _LETTER_GAP * size


def _pangram_words(available: Sequence[str]) -> list[str]:
    """A readable-ish string made only of the letters that exist so far."""
    letters = [name for name in available if len(name) == 1]
    if not letters:
        return list(available)
    text = ("a nose goes on and on a snag of songs one seen no one "
            "eases a nag as noses sang")
    words = [c for c in text if c == " " or c in letters]
    # collapse the runs of spaces a missing letter can leave behind
    kept: list[str] = []
    for char in words:
        if char == " " and (not kept or kept[-1] == " "):
            continue
        kept.append(char)
    if len([c for c in kept if c != " "]) < 12:
        kept = (list(letters) * 6)[:36]   # a very small corpus: just repeat it
    return kept[:72]


# ---------------------------------------------------------------------------
# §g 4: spacing, and §g 6: texture
# ---------------------------------------------------------------------------

#: x-height in pixels on the spacing sheet's shaped lines.
_SPACING_XHEIGHT_PX = 96
#: x-height in pixels in a texture block: reading size, where colour is judged.
_TEXTURE_XHEIGHT_PX = 22
#: Strings drawn on the spacing sheet — §c's control strings plus one pangram,
#: which is as much as fits legibly; the *gates* run over §c's whole corpus.
SPACING_SHEET_STRINGS: tuple[str, ...] = (
    "nn no on oo nono anon",
    "hamburgevons",
    "minimum",
    "sphinx of black quartz judge my vow",
)
#: The paragraph set in every column of the texture sheet.
TEXTURE_PARAGRAPH = (
    "the quick brown fox jumps over the lazy dog while sphinx of black "
    "quartz judge my vow and how vexingly quick daft zebras jump over "
    "five boxing wizards who jump quickly through the hamburgevons of "
    "a minimum rhythm in an even colour"
)
#: Line length of a texture block, in ems.
_TEXTURE_LINE_EM = 22.0


def _line_image(font, text: str, *, x_height_px: int) -> Image.Image:
    """One shaped line as black ink on white, x-height matched."""
    from phene_type.evaluate.rhythm import line_coverage

    coverage = line_coverage(font, text, x_height_px=x_height_px)
    return Image.fromarray(((1.0 - coverage) * 255).astype(np.uint8), "L")


def _shaped_fonts(font, references: Sequence[tuple[str, object]] | None,
                  refdata: Path | str = "refdata"):
    """``(ours, [references])`` as :class:`ShapedFont`, both from bytes."""
    from phene_type.evaluate.spacing_eval import ShapedFont, load_reference_fonts

    ours = ShapedFont.from_ttfont(font, label="phene-type")
    if references is None:
        return ours, load_reference_fonts(refdata)
    shaped = []
    for label, reference in references:
        try:
            shaped.append(ShapedFont.from_path(
                reference.path, label=label,           # type: ignore[attr-defined]
                face_index=reference.face_index,       # type: ignore[attr-defined]
                x_height=reference.x_height))          # type: ignore[attr-defined]
        except Exception:                # pragma: no cover - a damaged file
            continue
    return ours, shaped


def spacing_sheet(font, *, references: Sequence[tuple[str, object]] | None = None,
                  refdata: Path | str = "refdata",
                  strings: Sequence[str] = SPACING_SHEET_STRINGS,
                  title: str = "") -> Image.Image:
    """TEST-PLAN §g 4: shaped strings with every pair gap drawn and scored.

    Each pair gap is drawn as a bar *at its own width* in the same pixel scale
    as the letters above it, so the bars are a literal picture of the white the
    spacing engine produced; the number under each bar is the deviation from
    the best-matching reference design, coloured against §c's max gate.  The
    same strings in each reference follow underneath at the same x-height.
    """
    from phene_type.evaluate.spacing_eval import (
        GATES, TARGETS, filter_text, reference_designs,
    )

    ours, shaped = _shaped_fonts(font, references, refdata)
    available = ours.characters
    scale = _SPACING_XHEIGHT_PX / ours.x_height
    label_font = _font(13)
    small = _font(17)

    blocks: list[tuple[str, list]] = []
    for text in strings:
        filtered = filter_text(text, available)
        if len([c for c in filtered if c != " "]) < 2:
            continue
        rows = [("ours", _line_image(ours, filtered,
                                        x_height_px=_SPACING_XHEIGHT_PX),
                 ours.pair_gaps(filtered), ours)]
        for other in shaped:
            rows.append((other.label,
                         _line_image(other, filtered,
                                     x_height_px=_SPACING_XHEIGHT_PX),
                         other.pair_gaps(filtered), other))
        blocks.append((filtered, rows))
    if not blocks:
        return Image.new("RGB", (400, 80), (_BG, _BG, _BG))

    # reference gaps per design, for the deviation annotation
    design_gaps: dict[str, dict] = {}
    for design, labels in reference_designs(shaped):
        members = [f for f in shaped if f.label in labels]
        if not members:
            continue
        merged: dict[tuple[str, str], list[float]] = {}
        for filtered, _ in blocks:
            for member in members:
                for key, value in member.pair_gaps(filtered).items():
                    merged.setdefault(key, []).append(value.gap)
        design_gaps[design] = {k: sum(v) / len(v) for k, v in merged.items()}

    bar_room = 12
    gap_row = 78
    width = max(max(row[1].width for row in rows) for _, rows in blocks) + 2 * _MARGIN + 90
    height = _MARGIN + 26
    for _, rows in blocks:
        height += 24 + rows[0][1].height + bar_room + gap_row
        height += sum(row[1].height + 8 for row in rows[1:]) + 22
    sheet = Image.new("RGB", (width, height), (_BG, _BG, _BG))
    draw = ImageDraw.Draw(sheet)
    if title:
        draw.text((_MARGIN, 6), title, fill=_TEXT, font=_font(15))

    y = _MARGIN + 20
    for filtered, rows in blocks:
        draw.text((_MARGIN, y), f"'{filtered}'", fill=_TEXT, font=label_font)
        y += 22
        for index, (label, image, gaps, source) in enumerate(rows):
            draw.text((_MARGIN, y + image.height / 2 - 6), label,
                      fill=_METRIC, font=small)
            left = _MARGIN + 90
            sheet.paste(image.convert("RGB"), (left, y))
            if index == 0:
                _draw_gap_bars(draw, gaps, source, filtered, design_gaps,
                               left=left, top=y + image.height + 6,
                               scale=scale, font=small,
                               warn=TARGETS["max"], bad=GATES["max"])
                y += image.height + bar_room + gap_row
            else:
                y += image.height + 8
        y += 22
    return sheet


def _gap_span(source, left_glyph: str, right_glyph: str, delta: float):
    """``(gap, x0, x1, row)`` of the minimising row, in the left glyph's frame."""
    _, left_right = source.profile(left_glyph)
    right_left, _ = source.profile(right_glyph)
    best = None
    for index, (l_value, r_value) in enumerate(zip(left_right, right_left)):
        if not (math.isfinite(l_value) and math.isfinite(r_value)):
            continue
        gap = delta + r_value - l_value
        if best is None or gap < best[0]:
            best = (gap, l_value, delta + r_value, index)
    return best


def _draw_gap_bars(draw, gaps, source, text: str, design_gaps, *, left: int,
                   top: int, scale: float, font, warn: float, bad: float
                   ) -> None:
    """One bar per adjacent pair, drawn *at* the gap it measures.

    The bar spans exactly the two ink edges that produced §c's minimum, at the
    same pixel scale as the letters above, so its width is the white the
    engine made and its position is where that white is.  Under it: the
    deviation from the best-matching reference design (coloured against §c's
    target and gate) and the gap itself in x-heights.
    """
    run = source.shape(text)
    row_flip = 0
    for index in range(len(run) - 1):
        a, b = run[index], run[index + 1]
        if b.cluster - a.cluster != 1:
            continue
        key = (text[a.cluster], text[b.cluster])
        entry = gaps.get(key)
        if entry is None:
            continue
        span = _gap_span(source, a.glyph, b.glyph, b.origin - a.origin)
        if span is None:
            continue
        _, x0, x1, _row = span
        start = left + (a.origin + x0) * scale
        end = left + (a.origin + x1) * scale
        deviations = [abs(entry.gap - values[key])
                      for values in design_gaps.values() if key in values]
        deviation = min(deviations) if deviations else None
        colour = _GOOD
        if deviation is not None:
            colour = _BAD if deviation > bad else (
                _WARN if deviation > warn else _GOOD)
        draw.rectangle([start, top, max(end, start + 1.0), top + 10],
                       fill=colour)
        centre = 0.5 * (start + end)
        # two staggered label rows: adjacent gaps are closer than their labels
        offset = 15 + 30 * (row_flip % 2)
        row_flip += 1
        if deviation is not None:
            draw.text((centre, top + offset), f"{deviation:+.3f}", fill=colour,
                      font=font, anchor="ma")
        draw.text((centre, top + offset + 14), f"{entry.gap:.3f}", fill=_METRIC,
                  font=font, anchor="ma")


def texture_sheet(font, *, references: Sequence[tuple[str, object]] | None = None,
                  refdata: Path | str = "refdata",
                  paragraph: str = TEXTURE_PARAGRAPH,
                  title: str = "") -> Image.Image:
    """TEST-PLAN §g 6: a paragraph in ours and each reference, matched.

    Equal x-height *and* equal line length in ems, so the columns are directly
    comparable: a block that is greyer, stripier or more gappy than the
    references is the failure this sheet exists to expose.
    """
    from phene_type.evaluate.spacing_eval import filter_text

    ours, shaped = _shaped_fonts(font, references, refdata)
    available = ours.characters
    columns: list[tuple[str, list]] = []
    for source in [ours, *shaped]:
        words = [filter_text(word, available)
                 for word in paragraph.split(" ")]
        words = [word for word in words if word]
        lines = _wrap(source, words, _TEXTURE_LINE_EM)
        images = [_line_image(source, line, x_height_px=_TEXTURE_XHEIGHT_PX)
                  for line in lines]
        columns.append((source.label, images))
    if not columns:
        return Image.new("RGB", (400, 80), (_BG, _BG, _BG))

    block_width = max(max((i.width for i in images), default=1)
                      for _, images in columns)
    line_gap = 10
    block_height = max(sum(i.height + line_gap for _, images in columns
                           for i in images[:1]) or 1, 1)
    block_height = max(sum(i.height + line_gap for i in images)
                       for _, images in columns)
    width = _MARGIN * 2 + block_width
    height = _MARGIN + 26 + len(columns) * (block_height + 40)
    sheet = Image.new("RGB", (width, height), (_BG, _BG, _BG))
    draw = ImageDraw.Draw(sheet)
    if title:
        draw.text((_MARGIN, 6), title, fill=_TEXT, font=_font(15))
    y = _MARGIN + 20
    for label, images in columns:
        draw.text((_MARGIN, y), label, fill=_TEXT, font=_font(13))
        y += 18
        for image in images:
            sheet.paste(image.convert("RGB"), (_MARGIN, y))
            y += image.height + line_gap
        y += 22
    return sheet


def _wrap(source, words: Sequence[str], line_em: float) -> list[str]:
    """Greedy wrap at ``line_em`` ems, measured in the font's own advances."""
    limit = line_em * source.upem
    lines: list[str] = []
    current: list[str] = []
    width = 0.0
    space = source.upem * 0.28
    for word in words:
        advance = sum(g.advance for g in source.shape(word))
        if current and width + space + advance > limit:
            lines.append(" ".join(current))
            current, width = [word], advance
        else:
            width += (space + advance) if current else advance
            current.append(word)
    if current:
        lines.append(" ".join(current))
    return lines


# ---------------------------------------------------------------------------
# §g 7: the skeleton
# ---------------------------------------------------------------------------

def _skeleton_tile(glyph: ResolvedGlyph, scale: float, stem: float
                   ) -> Image.Image:
    frame = glyph.frame
    top = max(frame.ascender, frame.x_height) + 30
    bottom = min(frame.descender, 0.0) - 30
    pad = 40
    label_room = 170
    width = int((frame.body_right - frame.body_left) * scale) + 2 * pad + label_room
    height = int((top - bottom) * scale) + 2 * pad + 24
    tile = Image.new("RGB", (width, height), (_BG, _BG, _BG))
    draw = ImageDraw.Draw(tile)
    small = _font(12)

    def point(p: tuple[float, float]) -> tuple[float, float]:
        return (pad + p[0] * scale, height - 24 - pad - (p[1] - bottom) * scale)

    for label, y in (("baseline", 0.0), ("x", frame.x_height),
                     ("cap", frame.cap_height), ("desc", frame.descender)):
        yy = point((0.0, y))[1]
        draw.line([(0, yy), (width, yy)], fill=_GRID)
        draw.text((2, yy - 14), label, fill=_GRID, font=small)
    for x in (frame.body_left, frame.body_right):
        xx = point((x, 0.0))[0]
        draw.line([(xx, 0), (xx, height - 24)], fill=_GRID)

    for segment in glyph.segments:
        polyline: list[tuple[float, float]] = []
        for cubic in segment.centerline:
            for step in range(25):
                t = step / 24.0
                s = 1.0 - t
                polyline.append(point((
                    s ** 3 * cubic[0][0] + 3 * s * s * t * cubic[1][0]
                    + 3 * s * t * t * cubic[2][0] + t ** 3 * cubic[3][0],
                    s ** 3 * cubic[0][1] + 3 * s * s * t * cubic[1][1]
                    + 3 * s * t * t * cubic[2][1] + t ** 3 * cubic[3][1])))
        draw.line(polyline, fill=(215, 215, 225), width=max(1, int(stem * scale)),
                  joint="curve")
        draw.line(polyline, fill=(31, 119, 180), width=2)
        mid = polyline[len(polyline) // 2]
        draw.text((mid[0] + 4, mid[1] - 14), segment.id.split(".", 1)[-1],
                  fill=(31, 119, 180), font=small)

    for counter in glyph.counters:
        if counter.opening_chord is None:
            continue
        a, b = (point(counter.opening_chord[0]), point(counter.opening_chord[1]))
        steps = max(2, int(math.hypot(b[0] - a[0], b[1] - a[1]) / 8))
        for step in range(0, steps, 2):
            t0, t1 = step / steps, min(1.0, (step + 1) / steps)
            draw.line([(a[0] + (b[0] - a[0]) * t0, a[1] + (b[1] - a[1]) * t0),
                       (a[0] + (b[0] - a[0]) * t1, a[1] + (b[1] - a[1]) * t1)],
                      fill=(227, 119, 194), width=2)
        mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
        draw.text((mid[0] + 4, mid[1] + 2), f"{counter.id}:{counter.type}",
                  fill=(227, 119, 194), font=small)

    for junction in glyph.junctions:
        centre = point(junction.position)
        colour = _NODE_COLOUR.get(junction.kind, _TEXT)
        draw.ellipse([centre[0] - 5, centre[1] - 5, centre[0] + 5, centre[1] + 5],
                     fill=colour)
        draw.text((centre[0] + 7, centre[1] - 4),
                  f"{junction.id} ({junction.kind})", fill=colour, font=small)
    for terminal in glyph.terminals:
        centre = point(terminal.position)
        angle = math.radians(terminal.direction_deg)
        tip = (centre[0] + 26 * math.cos(angle), centre[1] - 26 * math.sin(angle))
        draw.ellipse([centre[0] - 4, centre[1] - 4, centre[0] + 4, centre[1] + 4],
                     outline=_TEXT, width=2)
        draw.line([centre, tip], fill=_TEXT, width=2)
        draw.text((centre[0] + 6, centre[1] + 4),
                  f"{terminal.id}:{terminal.style}", fill=_TEXT, font=small)
    draw.text((4, height - 20), glyph.name, fill=_TEXT, font=_font(16))
    return tile


def skeleton_sheet(resolved: Mapping[str, ResolvedGlyph], stem: float, *,
                   scale: float = 0.55, title: str = "") -> Image.Image:
    """Every resolved skeleton on one sheet, labelled by junction kind."""
    names = sorted(resolved)
    tiles = [_skeleton_tile(resolved[name], scale, stem) for name in names
             if resolved[name].segments]
    if not tiles:
        return Image.new("RGB", (200, 60), (_BG, _BG, _BG))
    columns = min(3, len(tiles))
    rows = int(math.ceil(len(tiles) / columns))
    cell_w = max(tile.width for tile in tiles)
    cell_h = max(tile.height for tile in tiles)
    sheet = Image.new("RGB", (columns * cell_w, rows * cell_h + 24),
                      (_BG, _BG, _BG))
    for index, tile in enumerate(tiles):
        sheet.paste(tile, ((index % columns) * cell_w,
                           24 + (index // columns) * cell_h))
    if title:
        ImageDraw.Draw(sheet).text((8, 5), title, fill=_TEXT, font=_font(15))
    return sheet


# ---------------------------------------------------------------------------
# driver entry point
# ---------------------------------------------------------------------------

def write_all(result, *, directory: Path | str, genome: Genome,
              renderer: str, references: Sequence[tuple[str, object]] | None = None,
              compare: bool = True) -> tuple[Path, ...]:
    """Write every specimen sheet; returns the paths written.

    The three base sheets (§g 1, 3, 7) always, plus the per-glyph compare
    sheets (§g 2), the waterfall (§g 5), spacing (§g 4) and texture (§g 6).
    ``compare`` sheets need at least one fit-set face — with none present (a
    clean clone, which fetches no font) they are skipped rather than written
    empty.  Spacing and texture degrade instead of skipping: with
    no reference they show our own setting with the gaps drawn but no
    deviations, which is still the sheet a human needs.
    """
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    stem = float(next(iter(result.resolved.values())).style.stem_width)
    label = f"{genome.name} / {renderer}"
    written: list[Path] = []

    sheets = [
        ("glyphset.png", glyphset_sheet(result.resolved, result.outlines,
                                        title=f"glyph set - {label}")),
        ("junctions.png", junctions_sheet(result.resolved, result.outlines, stem,
                                          title=f"junctions - {label}")),
        ("skeleton.png", skeleton_sheet(result.resolved, stem,
                                        title=f"skeletons - {label}")),
        ("waterfall.png", waterfall_sheet(result.resolved, result.outlines,
                                          title=f"waterfall - {label}")),
        ("spacing.png", spacing_sheet(result.font, references=references,
                                      title=f"spacing - {label}")),
        ("texture.png", texture_sheet(result.font, references=references,
                                      title=f"texture - {label}")),
    ]
    for name, image in sheets:
        path = directory / name
        image.save(path)
        written.append(path)

    if compare:
        from phene_type.evaluate.raster import GlyphShape

        faces = load_references() if references is None else list(references)
        if faces:
            for name in sorted(result.resolved):
                contours = result.outlines.get(name)
                if not contours:
                    continue
                glyph = result.resolved[name]
                character = (chr(glyph.codepoint)
                             if glyph.codepoint is not None else name)
                shape = GlyphShape(name=character, contours=contours,
                                   x_height=glyph.frame.x_height,
                                   upem=glyph.frame.upm, source="phene-type")
                try:
                    sheet, _ = compare_sheet(shape, faces,
                                             title=f"compare {name} - {label}")
                except KeyError:               # pragma: no cover - odd glyph
                    continue
                path = directory / f"compare-{compare_filename_stem(name)}.png"
                sheet.save(path)
                written.append(path)
    return tuple(written)
