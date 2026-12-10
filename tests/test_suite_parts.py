"""The CI split of the fast suite runs every test exactly once."""

from __future__ import annotations

import pytest

from conftest import in_part

IDS = [f"tests/test_{name}.py::test_{index}[{case}]"
       for name in ("build", "render", "spacing")
       for index in range(40) for case in ("a", "b")]


@pytest.mark.parametrize("count", [1, 2, 4, 7])
def test_every_test_is_in_exactly_one_part(count):
    for nodeid in IDS:
        holders = [k for k in range(1, count + 1)
                   if in_part(nodeid, f"{k}/{count}")]
        assert len(holders) == 1, (nodeid, holders)


def test_four_parts_are_each_a_fair_share():
    sizes = [sum(in_part(nodeid, f"{k}/4") for nodeid in IDS)
             for k in range(1, 5)]
    assert min(sizes) > len(IDS) / 8, sizes


@pytest.mark.parametrize("part", ["0/4", "5/4", "x/4", "3"])
def test_a_malformed_part_is_refused(part):
    with pytest.raises(ValueError):
        in_part("tests/test_build.py::test_x", part)
