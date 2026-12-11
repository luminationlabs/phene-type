"""OTF compilation with fontTools ``FontBuilder`` (ARCHITECTURE §9).

CFF outlines, because the whole system authors cubics (decision 11); ``cmap``
from the corpus codepoints; metadata from the genome's metrics.

**Hints.**  The CFF private dictionary carries the font-level hints --
alignment zones (``BlueValues``, ``OtherBlues``, ``BlueScale``,
``BlueShift``, ``BlueFuzz``) and standard stems (``StdVW``, ``StdHW``,
``StemSnapV``, ``StemSnapH``) -- read off the font being built by
:mod:`phene_type.build.hints`, which states the rule.  They move no outline.
No glyph carries a stem hint.

**Kerning.**  ``build_font`` takes an optional
:class:`~phene_type.spacing.kerning.KerningPlan`; when one is given, its ``kern``
feature is generated and compiled into GPOS by
:mod:`phene_type.build.features` (feaLib) before the font is returned.  Passing
``None`` — which is what a genome with no ``kerning`` block produces — leaves
the font with no GPOS at all, so a kern-off font remains buildable and
byte-comparable.

**Spacing.**  ``hmtx`` comes from the profile-area engine
(:mod:`phene_type.spacing.sidebearings`, ARCHITECTURE §9): :func:`spaced_glyph`
turns one rendered outline plus a :class:`~phene_type.spacing.sidebearings.
SpacingPolicy` into a :class:`CompiledGlyph` whose advance and origin shift are
the engine's, rounded once at the very end so a body-coordinate outline and its
metrics cannot drift apart.  :data:`PROVISIONAL_SIDEBEARING` and
:func:`compile_glyphs` are the even-sidebearing path — the A/B control the
spacing evaluation compares against, and the fallback for a glyph with no ink
inside the spacing band.

**Determinism.**  ``head.created`` and ``head.modified`` come from
``SOURCE_DATE_EPOCH`` if the environment sets it and from
:data:`DEFAULT_SOURCE_DATE_EPOCH` otherwise, so two builds of the same
``(corpus, genome, seed)`` are byte-identical (TEST-PLAN §e.1).  Nothing else
in the pipeline observes wall-clock time.

**Licence records (nameIDs 0, 13, 14).**  A font built by this engine is
**unencumbered output** -- the output exception in ``LICENSE-CORPUS`` says the
project claims nothing in it -- and the font itself now says so, because a
generated font that carries no licence record at all is a font whose terms a
downstream user cannot discover, so ``build_font`` stamps
:data:`DEFAULT_COPYRIGHT` at nameID 0 and :data:`DEFAULT_LICENSE_DESCRIPTION`
at nameID 13; both are overridable per call, and passing ``None`` omits the
record entirely.  nameID 14 (licence URL) is written only when the caller
supplies one -- the project has no canonical URL to point at yet, and stamping
a URL that does not resolve would be worse than stamping none.  A caller
shipping a font commercially is expected to replace nameID 0 with their own
notice; that is what the default record tells them to do.

**``space``.**  A metrics-only glyph is a driver-level affordance here: if the
caller supplies no ``space``, one is synthesized with an empty outline and an
advance of ``genome.spacing.word_space × upm`` when the genome states it, else
:data:`FALLBACK_WORD_SPACE` × the standard body width.  ``.notdef`` is likewise
synthesized empty when absent — a font without it is invalid.
"""

from __future__ import annotations

import math
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Mapping, Sequence

from fontTools.fontBuilder import FontBuilder
from fontTools.misc.timeTools import timestampSinceEpoch
from fontTools.pens.t2CharStringPen import T2CharStringPen
from fontTools.ttLib import TTFont

from phene_type.build.features import add_kerning
from phene_type.build.hints import private_dict
from phene_type.model.description import Genome
from phene_type.model.frames import Frame
from phene_type.render.base import Contour
from phene_type.spacing.kerning import KerningPlan
from phene_type.spacing.sidebearings import (
    GlyphSpacing,
    SpacingPolicy,
    glyph_spacing,
)

__all__ = [
    "CompiledGlyph",
    "DEFAULT_COPYRIGHT",
    "DEFAULT_LICENSE_DESCRIPTION",
    "DEFAULT_SOURCE_DATE_EPOCH",
    "FALLBACK_WORD_SPACE",
    "NOTDEF",
    "PROVISIONAL_SIDEBEARING",
    "SPACE",
    "build_font",
    "compile_glyphs",
    "provisional_sidebearing",
    "source_date_epoch",
    "spaced_glyph",
    "translate",
    "word_space_advance",
]

#: 2010-01-01T00:00:00Z — the fixed build clock when the environment is silent.
DEFAULT_SOURCE_DATE_EPOCH = 1262304000
#: The provisional sidebearing, as a fraction of the glyph's body width.
#: Anchor: a reference face's ``n`` rsb ≈ 69 / body ≈ 425 at UPM 1000
#: (refdata §5).
PROVISIONAL_SIDEBEARING = 0.16
#: Word space as a fraction of the standard body width, when the genome does
#: not state ``spacing.word_space``.
FALLBACK_WORD_SPACE = 0.5
NOTDEF = ".notdef"
SPACE = "space"

#: nameID 0.  The engine claims nothing in what it draws — the output
#: exception in ``LICENSE-CORPUS`` is explicit that a built font is not
#: Adapted Material — so the default copyright record asserts no ownership
#: and tells the builder to put their own notice here.
DEFAULT_COPYRIGHT = (
    "Generated by PheneType. The PheneType project claims no rights in this "
    "font. Replace this notice with your own before distributing."
)
#: nameID 13.  Stated positively, because "no licence record" reads to a
#: downstream user as "terms unknown", which is exactly wrong here.
DEFAULT_LICENSE_DESCRIPTION = (
    "This font is unencumbered. The PheneType project imposes no licence on "
    "fonts built with it: use, sell, embed, modify and relicense it under "
    "any terms you choose. PheneType's own licences — Apache-2.0 for the "
    "engine, CC BY-SA 4.0 for the letterform corpus — do not extend to it."
)


@dataclass(frozen=True)
class CompiledGlyph:
    """One glyph ready for the compiler: outline in body coordinates.

    ``contours`` have x = 0 at the left *body* edge (ARCHITECTURE §4); the
    compiler shifts them right by ``left_sidebearing`` so the font's origin is
    where a text engine expects it.  ``advance`` already includes both
    sidebearings.  A glyph with no contours is metrics-only.
    """

    name: str
    codepoint: int | None
    contours: tuple[Contour, ...]
    advance: int
    left_sidebearing: int


def source_date_epoch(default: int = DEFAULT_SOURCE_DATE_EPOCH) -> int:
    """``SOURCE_DATE_EPOCH`` from the environment, else the fixed constant."""
    raw = os.environ.get("SOURCE_DATE_EPOCH")
    if raw is None:
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def _round(value: float) -> int:
    return int(math.floor(value + 0.5) if value >= 0 else math.ceil(value - 0.5))


def provisional_sidebearing(body_width: float,
                            fraction: float = PROVISIONAL_SIDEBEARING) -> int:
    """The provisional even sidebearing for a body of ``body_width`` units."""
    return _round(fraction * body_width)


def word_space_advance(genome: Genome) -> int:
    """Advance of the ``space`` glyph in font units.

    ``genome.spacing.word_space`` (in ems) when the genome states it; otherwise
    :data:`FALLBACK_WORD_SPACE` of ``n``'s own body width, which is the
    affordance for a corpus that has no ``space`` at all.
    """
    upm = int(genome.metrics["upm"])
    word_space = genome.spacing.get("word_space")
    if word_space is not None:
        return _round(float(word_space) * upm)  # type: ignore[arg-type]
    standard = float(genome.widths.get("n@width", 0.5))
    return _round(FALLBACK_WORD_SPACE * standard * upm)


def translate(contours: Iterable[Contour], dx: float, dy: float = 0.0
              ) -> tuple[Contour, ...]:
    """Rigidly translate contours."""
    return tuple(
        tuple(tuple((x + dx, y + dy) for x, y in cubic) for cubic in contour)
        for contour in contours
    )


# ---------------------------------------------------------------------------
# charstrings
# ---------------------------------------------------------------------------

def _is_line(cubic) -> bool:
    """Whether the segment traces a straight line, so ``lineTo`` is exact."""
    (x0, y0), c1, c2, (x3, y3) = cubic
    dx, dy = x3 - x0, y3 - y0
    for cx, cy in (c1, c2):
        if abs((cx - x0) * dy - (cy - y0) * dx) > 1e-9:
            return False
        along = (cx - x0) * dx + (cy - y0) * dy
        if along < -1e-9 or along > dx * dx + dy * dy + 1e-9:
            return False
    return True


def _charstring(glyph: CompiledGlyph):
    pen = T2CharStringPen(glyph.advance, None)
    for contour in translate(glyph.contours, glyph.left_sidebearing):
        pen.moveTo(contour[0][0])
        for cubic in contour:
            if _is_line(cubic):
                pen.lineTo(cubic[3])
            else:
                pen.curveTo(cubic[1], cubic[2], cubic[3])
        pen.closePath()
    return pen.getCharString()


def _ink_bounds(glyphs: Sequence[CompiledGlyph]) -> tuple[float, float]:
    """``(min y, max y)`` of every glyph's ink, in font units."""
    lows: list[float] = []
    highs: list[float] = []
    for glyph in glyphs:
        for contour in glyph.contours:
            for cubic in contour:
                for _, y in cubic:
                    lows.append(y)
                    highs.append(y)
    if not lows:
        return (0.0, 0.0)
    return (min(lows), max(highs))


# ---------------------------------------------------------------------------
# the build
# ---------------------------------------------------------------------------

def spaced_glyph(name: str, codepoint: int | None,
                 contours: Sequence[Contour], frame: Frame,
                 policy: SpacingPolicy,
                 vertical: str = "x") -> tuple[CompiledGlyph, GlyphSpacing]:
    """One rendered glyph with real sidebearings (ARCHITECTURE §9).

    ``vertical`` is the glyph's ``frame.vertical`` (``"x"`` or ``"cap"``): the
    spacing engine samples a glyph over its own frame's band (ARCHITECTURE
    §9), and the driver is where that fact reaches it.

    Rounding happens once, here: the origin shift and the advance are each
    rounded from the engine's exact values, so the compiled advance can differ
    from ``lsb + ink + rsb`` by at most one unit — the same slack integer font
    units impose on the reference fonts.
    """
    spacing = glyph_spacing(name, contours, frame, policy, vertical)
    return CompiledGlyph(
        name=name,
        codepoint=codepoint,
        contours=tuple(contours),
        advance=_round(spacing.advance),
        left_sidebearing=_round(spacing.origin_shift),
    ), spacing


def compile_glyphs(outlines: Mapping[str, tuple[Contour, ...]],
                   *, codepoints: Mapping[str, int | None],
                   body_widths: Mapping[str, float],
                   fraction: float = PROVISIONAL_SIDEBEARING
                   ) -> tuple[CompiledGlyph, ...]:
    """Attach provisional even sidebearings to rendered outlines.

    Not the shipped path -- :func:`spaced_glyph` is -- but the control the
    spacing evaluation measures the engine's improvement against.
    """
    compiled: list[CompiledGlyph] = []
    for name in sorted(outlines):
        body = float(body_widths[name])
        sidebearing = provisional_sidebearing(body, fraction)
        compiled.append(CompiledGlyph(
            name=name,
            codepoint=codepoints.get(name),
            contours=tuple(outlines[name]),
            advance=_round(body) + 2 * sidebearing,
            left_sidebearing=sidebearing,
        ))
    return tuple(compiled)


def build_font(glyphs: Sequence[CompiledGlyph], *, genome: Genome,
               family: str | None = None, style: str = "Regular",
               version: str = "0.1", epoch: int | None = None,
               kerning: KerningPlan | None = None,
               copyright: str | None = DEFAULT_COPYRIGHT,
               license_description: str | None = DEFAULT_LICENSE_DESCRIPTION,
               license_url: str | None = None,
               designer: str | None = None,
               manufacturer: str | None = None) -> TTFont:
    """Compile glyphs into an in-memory OTF (CFF outlines; GPOS when kerned).

    ``copyright`` (nameID 0), ``license_description`` (13), ``license_url``
    (14), ``designer`` (9) and ``manufacturer`` (8) are the distribution
    records.  Each is omitted from the ``name`` table when it is ``None``,
    which is the default for the last three.  The first two default to
    :data:`DEFAULT_COPYRIGHT` and :data:`DEFAULT_LICENSE_DESCRIPTION`, which
    say the same thing the output exception in ``LICENSE-CORPUS`` says: the
    font is unencumbered and the project claims nothing in it.  A caller
    shipping a font should pass their own ``copyright``.
    """
    upm = int(genome.metrics["upm"])
    x_height = _round(genome.metrics["x_height"])
    cap_height = _round(genome.metrics["cap_height"])
    ascender = _round(genome.metrics["ascender"])
    descender = _round(genome.metrics["descender"])

    by_name = {glyph.name: glyph for glyph in glyphs}
    if NOTDEF not in by_name:
        by_name[NOTDEF] = CompiledGlyph(
            name=NOTDEF, codepoint=None, contours=(),
            advance=word_space_advance(genome), left_sidebearing=0)
    if SPACE not in by_name:
        by_name[SPACE] = CompiledGlyph(
            name=SPACE, codepoint=0x20, contours=(),
            advance=word_space_advance(genome), left_sidebearing=0)
    order = [NOTDEF] + sorted(name for name in by_name if name != NOTDEF)
    ordered = [by_name[name] for name in order]

    family_name = family or f"PheneType {genome.name}"
    ps_name = "".join(ch for ch in f"{family_name}-{style}"
                      if ch.isalnum() or ch in "-").replace(" ", "")

    builder = FontBuilder(upm, isTTF=False)
    builder.setupGlyphOrder(order)
    builder.setupCharacterMap({
        glyph.codepoint: glyph.name for glyph in ordered
        if glyph.codepoint is not None
    })
    builder.setupCFF(
        ps_name,
        {"FullName": f"{family_name} {style}", "FamilyName": family_name,
         "Weight": style, "version": version},
        {glyph.name: _charstring(glyph) for glyph in ordered},
        private_dict(genome, {glyph.name: glyph.contours for glyph in ordered
                              if glyph.contours}),
    )
    builder.setupHorizontalMetrics({
        glyph.name: (glyph.advance, _glyph_lsb(glyph)) for glyph in ordered
    })
    builder.setupHorizontalHeader(ascent=ascender, descent=descender,
                                  lineGap=0)
    ink_low, ink_high = _ink_bounds(ordered)
    names = {
        "familyName": family_name,
        "styleName": style,
        "uniqueFontIdentifier": f"{ps_name};PheneType;{version}",
        "fullName": f"{family_name} {style}",
        "psName": ps_name,
        "version": f"Version {version}",
    }
    # A ``None`` record is an absent record, not an empty string: a name
    # table with nameID 13 present but blank claims terms and states none.
    for key, value in (("copyright", copyright),
                       ("licenseDescription", license_description),
                       ("licenseInfoURL", license_url),
                       ("designer", designer),
                       ("manufacturer", manufacturer)):
        if value is not None:
            names[key] = value
    builder.setupNameTable(names)
    builder.setupOS2(
        sTypoAscender=ascender,
        sTypoDescender=descender,
        sTypoLineGap=0,
        usWinAscent=max(ascender, _round(ink_high)),
        usWinDescent=max(-descender, _round(-ink_low)),
        sxHeight=x_height,
        sCapHeight=cap_height,
        achVendID="PHEN",
        fsType=0,
        usWeightClass=400,
        usWidthClass=5,
        sFamilyClass=0,
        panose=dict(bFamilyType=2, bSerifStyle=11, bWeight=5, bProportion=4,
                    bContrast=0, bStrokeVariation=0, bArmStyle=0, bLetterForm=0,
                    bMidline=0, bXHeight=0),
    )
    builder.setupPost(isFixedPitch=0, italicAngle=0.0,
                      underlinePosition=-_round(0.1 * upm),
                      underlineThickness=_round(0.05 * upm))

    stamp = timestampSinceEpoch(source_date_epoch() if epoch is None else epoch)
    head = builder.font["head"]
    head.created = stamp
    head.modified = stamp
    head.fontRevision = float(version)
    if kerning is not None:
        add_kerning(builder.font, kerning)
    return builder.font


def _glyph_lsb(glyph: CompiledGlyph) -> int:
    """hmtx left sidebearing: the ink's own left edge after the shift."""
    xs = [x for contour in glyph.contours for cubic in contour for x, _ in cubic]
    if not xs:
        return 0
    return _round(min(xs)) + glyph.left_sidebearing


def save(font: TTFont, path: str | Path) -> Path:
    """Write the font to ``path`` (parents created), returning the path."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    font.save(str(path))
    return path
