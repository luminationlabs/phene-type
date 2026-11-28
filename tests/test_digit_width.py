"""Every digit's ink width over cap height.

``tools/measure_digit_width.py`` reads the digits' ink boxes with
``measure_cap_width.py``'s own instrument: the rows the width name the
digits share with E and F (``width: like(E)``) waited on, since R1 refuses a
name one of whose members has no row.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]

DIGITS = ("zero", "two", "three", "four", "five", "six", "seven", "eight",
          "nine")
ROWS = tuple(f"{d}_ink_width_over_cap_height" for d in DIGITS)
CLASSES = {"sans/geometric", "sans/grotesque", "sans/humanist", "serif"}


@pytest.fixture(scope="module")
def rows():
    data = json.loads((ROOT / "refdata" / "wide" / "verdicts.json")
                      .read_text("utf-8"))
    return {r["measure"]: r for r in data}


@pytest.mark.parametrize("row", ROWS)
def test_the_rows_are_landed_by_class(rows, row):
    assert rows[row]["n"] >= 70, row
    assert set(rows[row]["classes"]) == CLASSES


def test_the_one_is_not_landed_twice(rows):
    """The 1's quantity ships as `one_width_over_cap_height`; the probe
    reproduces it and does not land it again."""
    assert "one_width_over_cap_height" in rows
    assert "one_ink_width_over_cap_height" not in rows


def test_the_serif_class_draws_its_digits_narrower_than_its_e(rows):
    """Why E@width cannot stand for its digit members on the serif class:
    every serif digit's class mean lies more than its own class sd under
    the E's (0.791 of cap)."""
    e = rows["E_ink_width_over_cap_height"]["classes"]["serif"]["mean"]
    for row in ROWS:
        entry = rows[row]["classes"]["serif"]
        assert e - entry["mean"] > entry["sd"], row
