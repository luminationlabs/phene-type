"""`tools/analyze_wide.py`: the face a verdict row names at each extreme.

The row is tracked and compared by exact identity, so the face it names must
not follow float noise: values are compared rounded well inside the row's
own tolerance, and a tie goes to the lower face id.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(ROOT / "tools"))

import analyze_wide  # noqa: E402


def test_faces_tied_inside_the_quantum_go_to_the_lower_id():
    labels = ["face-62", "face-36", "face-9"]
    noise = [-3.5e-13, -2.8e-13, 4.0]
    assert analyze_wide.extreme_face(noise, labels, 3.0, lowest=True) == "face-36"
    flipped = [-2.8e-13, -3.5e-13, 4.0]
    assert analyze_wide.extreme_face(flipped, labels, 3.0, lowest=True) == "face-36"


def test_a_real_difference_still_decides_the_extreme():
    labels = ["face-62", "face-36", "face-9"]
    values = [0.1, 0.2, 4.0]
    assert analyze_wide.extreme_face(values, labels, 3.0, lowest=True) == "face-62"
    assert analyze_wide.extreme_face(values, labels, 3.0, lowest=False) == "face-9"


def test_ids_order_by_number_not_by_text():
    labels = ["face-10", "face-9"]
    assert analyze_wide.extreme_face([1.0, 1.0], labels, 0.03, lowest=True) == "face-9"
