"""`partway(<edge>, <waypoint id>, dof(<feature>))`: a share of the clear width
between an edge and a named waypoint, the share a freedom.

DESCRIPTION-SPEC §2.  The description names the two things the point stands
between and the freedom that says how far across; it carries no number.
"""
from __future__ import annotations

import pytest

from phene_type.model.errors import SchemaError
from phene_type.model.placement import parse_placement


@pytest.mark.parametrize("text,axis,message", [
    ("partway(stem, side)", "h", "takes the edge it starts from"),
    ("partway(stem, side, dof(x), dof(y))", "h", "takes the edge it starts from"),
    ("partway(stem, side, dof(x))", "v", "horizontal placement"),
    ("partway(stem, side, 0.5)", "h", "is a dof"),
    ("partway(stem, side, centre)", "h", "is a dof"),
])
def test_a_malformed_partway_is_refused(text, axis, message):
    with pytest.raises(SchemaError, match=message):
        parse_placement(text, axis=axis, where="t")
