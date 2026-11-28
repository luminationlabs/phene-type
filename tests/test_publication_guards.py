"""The font-binary guard, which must run on every change, not only before a
release.

``test_not_one_font_binary_is_version_controlled``
    BOUNDARIES §3 and the ``.gitignore``'s first rule, made a gate.  A font
    binary that reaches the index is a licence breach the moment it is pushed,
    so this cannot wait for ``-m release``.

Its companion, the face-name rule -- no file outside ``refdata/fonts.yaml``
names a reference face -- is ``tests/test_face_names.py``, and runs on every
change too: a name lands in a comment as easily as in a value.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_not_one_font_binary_is_version_controlled():
    """BOUNDARIES §3 and the .gitignore's first rule, made a gate."""
    tracked = subprocess.run(["git", "ls-files"], cwd=ROOT, check=True,
                             capture_output=True, text=True).stdout.split()
    fonts_tracked = [p for p in tracked
                     if p.lower().endswith((".ttf", ".otf", ".ttc", ".woff",
                                            ".woff2"))]
    assert not fonts_tracked, (
        "font binaries are tracked: " + ", ".join(fonts_tracked))
