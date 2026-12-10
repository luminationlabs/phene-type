"""The README's figures are generated, and the tracked ones are current.

`tools/readme_figures.py` draws `docs/figures/*.svg` from the real pipeline
for a pinned genome, renderer and seed.  The SVGs are generated files, so
the tool is their source: a fresh run in a NEW process (the corpus and the
builds are cached in-process, so a re-run in this one would prove nothing)
must reproduce every tracked figure byte for byte.

The byte check redraws the four figures from the pipeline (about two minutes
of builds), so it is a release check; `tools/rerecord.py` redraws them
after a change, and the release suite holds them to it.  The
shape checks below read only the tracked files and stay in the fast suite.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "tools" / "readme_figures.py"
FIGURES = ROOT / "docs" / "figures"


@pytest.mark.release
def test_the_tracked_figures_regenerate_byte_for_byte():
    run = subprocess.run([sys.executable, str(TOOL), "--check"], cwd=ROOT,
                         capture_output=True, text=True, timeout=300)
    assert run.returncode == 0, run.stdout + run.stderr


def test_the_readme_shows_every_figure_and_each_is_self_contained():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    figures = sorted(FIGURES.glob("*.svg"))
    assert figures, "docs/figures/ holds no figure"
    for path in figures:
        assert f"docs/figures/{path.name}" in readme, \
            f"README.md does not show {path.name}"
        text = path.read_text(encoding="utf-8")
        # no raster, no external reference, no font binary inside
        for banned in ("<image", "href=", "@font-face", "url("):
            assert banned not in text, f"{path.name} carries {banned!r}"
        # 256 KB, raised from 200 KB for the specimen: it sets about 500
        # glyphs from their real outlines (no <use>, which needs href=), and
        # each costs what its points cost
        assert len(text.encode("utf-8")) < 256_000, f"{path.name} is too big"
