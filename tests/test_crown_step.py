"""The class crown step lands on its row on the drawn ink.

Rule (2026-12-09): ``b_crown_offset_over_ink_width`` is an offset from the
INK centre over the INK width, positive away from the stem, read on the
population's ink by ``tools/measure_settling.py`` (``crown_centre``).  The
resolver places a ``beside(centre, away: <stem>)`` crown in the body frame,
so it converts the row with the ink the genome's own renderer draws past the
body (``Genome.reach``, R7's reading).  The drawn crown of b, d, p and q, read
by that same probe on the build, stands within half the narrowest class sd of
the row (``CROWN_TOLERANCE``) on every shipped style under its own renderer.

Before the conversion the slab draft's crowns read 0.180 against its class's
0.11: the slab at the stem's foot pulls the ink centre toward the stem, and a
step taken from the body's centre counted that offset twice.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

from phene_type import api
from phene_type.resolver.resolve import class_step_glyphs

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import measure_settling  # noqa: E402

#: Half the narrowest class sd of ``b_crown_offset_over_ink_width``
#: (geometric 0.0140, grotesque 0.0154, humanist 0.0157, serif 0.0250; the
#: 72-face verdicts, refdata/wide/verdicts.json).
CROWN_TOLERANCE = 0.007

#: Every glyph the probe's global readings stand on (x-height, cap height,
#: ascender, descender, the stems) and the four bowls it reads.
GLYPHS = sorted(set("bdpqxHhklfgyjno"))

BOWLS = ("b", "d", "p", "q")


@pytest.fixture(scope="module")
def corpus():
    return api.load_corpus()


@pytest.mark.parametrize("name", api.shipped_genomes())
def test_crown_reads_its_row_on_the_drawn_ink(name, corpus, tmp_path):
    genome = api.load_genome(name)
    if not set(BOWLS) <= set(class_step_glyphs(corpus, genome)):
        pytest.skip(f"{name} draws none of b, d, p, q by a class crown step")
    # the class table's row for the genome's class: the column of
    # b_crown_offset_over_ink_width the resolver's step reads
    want = float(corpus.registry.class_value("crown_step", genome.style_class))
    built = api.build(corpus, genome, renderer=genome.renderer, seed=7,
                      epoch=0, glyphs=GLYPHS)
    path = api.save_font(built.font, tmp_path / f"{name}.otf")
    profile = measure_settling.SettlingProfile(str(path), name,
                                               genome.style_class)
    read = profile.m_bowl_family()
    for glyph in BOWLS:
        got = read[f"{glyph}_crown_offset_over_ink_width"]
        assert abs(got - want) <= CROWN_TOLERANCE, (
            f"{name} {glyph}: drawn crown offset {got:.4f} against the "
            f"{genome.style_class} row {want:.4f} (tolerance {CROWN_TOLERANCE})")
