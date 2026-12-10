"""`tools/rerecord.py`, the one re-record command: the parts that need no build.

The whole command builds every shipped and draft build twice and measures the
population, so it is exercised by running it (CONTRIBUTING, "Re-record after
a change that moves a shape").  What is checked here is what it draws from
outlines it is handed, and that it re-records through the one writer of the
build-digest fixture.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "tools"


def _tool(name: str):
    if str(TOOLS) not in sys.path:
        sys.path.insert(0, str(TOOLS))
    spec = importlib.util.spec_from_file_location(name, TOOLS / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _square(x0, y0, size):
    corners = [(x0, y0), (x0 + size, y0), (x0 + size, y0 + size),
               (x0, y0 + size)]
    contour = []
    for (ax, ay), (bx, by) in zip(corners, corners[1:] + corners[:1]):
        contour.append([[ax, ay], [ax + (bx - ax) / 3, ay + (by - ay) / 3],
                        [ax + 2 * (bx - ax) / 3, ay + 2 * (by - ay) / 3],
                        [bx, by]])
    return [contour]


def test_the_what_moved_image_draws_one_row_per_moved_glyph(tmp_path):
    from PIL import Image

    tool = _tool("rerecord")
    before = {"a": _square(0, 0, 100), "b": _square(0, 0, 100)}
    after = {"a": _square(20, 0, 100), "b": _square(0, 0, 120)}
    out = tool.what_moved_image("g/r", ["a", "b"], before, after,
                                tmp_path / "moved.png")
    image = Image.open(out).convert("RGB")
    # three panels across, one row per glyph under a title strip
    assert image.width == 3 * 260
    assert image.height == 24 + 2 * (260 + 18)
    # the overlay panel holds ink only one side drew: red before, blue after
    import numpy as np

    overlay = np.asarray(image.crop((2 * 260, 24 + 18, 3 * 260, 24 + 278)))
    pixels = {tuple(int(v) for v in px) for px in overlay.reshape(-1, 3)}
    assert any(r > 200 and g < 60 and b < 60 for r, g, b in pixels), "no red"
    assert any(b > 200 and r < 60 and g < 60 for r, g, b in pixels), "no blue"


def test_the_digests_are_written_by_the_runners_one_writer():
    source = (TOOLS / "rerecord.py").read_text(encoding="utf-8")
    assert "regenerate_all.write_build_digests(" in source
    runner = (TOOLS / "regenerate_all.py").read_text(encoding="utf-8")
    assert runner.count("open(BUILD_DIGESTS, \"w\")") == 1
