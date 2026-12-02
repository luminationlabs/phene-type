"""The identity-blindness helper (``tests/renaming.py``) checks itself.

The helper is only worth what it renames.  Two things hold it to account:
every field of every resolved record is classified as a spelling or as
structure, so a new field cannot slip past unclassified; and a renderer that
cheats -- draws differently when it recognises one particular spelling, of any
kind the helper renames -- is caught by the helper's own comparison.
"""

from __future__ import annotations

import dataclasses

import pytest

from phene_type import api
from phene_type.model import resolved as resolved_model
from phene_type.render import grotesque
from renaming import FIELDS, assert_identity_blind, renamed

GENOME = "neutral-grotesque"
SEED = 7


@pytest.fixture(scope="module")
def glyphs():
    corpus = api.load_corpus()
    result = api.resolve(corpus, api.load_genome(GENOME), seed=SEED).glyphs
    return [result[name] for name in sorted(result)]


def test_every_field_of_every_record_is_classified():
    records = {name: getattr(resolved_model, name) for name in FIELDS}
    for name, record in records.items():
        assert {f.name for f in dataclasses.fields(record)} \
            == set(FIELDS[name]), name
    named = {name for name in resolved_model.__all__
             if dataclasses.is_dataclass(getattr(resolved_model, name))}
    assert named - {"Frame"} == set(FIELDS)


#: Each kind of spelling the helper renames, as a reader of a glyph.
_SPELLINGS = {
    "glyph name": lambda g: {g.name},
    "codepoint": lambda g: {g.codepoint} - {None},
    "segment id": lambda g: {s.id for s in g.segments},
    "parent edge": lambda g: {s.parent_edge for s in g.segments},
    "segment start/end node": lambda g: {n for s in g.segments
                                         for n in (s.start, s.end)} - {None},
    "junction id": lambda g: {j.id for j in g.junctions},
    "junction member segment": lambda g: {m.segment for j in g.junctions
                                          for m in j.members},
    "terminal id": lambda g: {t.id for t in g.terminals},
    "terminal segment": lambda g: {t.segment for t in g.terminals},
    "counter id": lambda g: {c.id for c in g.counters},
    "boundary span segment": lambda g: {b.segment for c in g.counters
                                        for b in c.boundary},
    "counter opening node": lambda g: {n for c in g.counters
                                       for n in c.opening},
}


def _cheat(read, spelling):
    """A grotesque that moves its ink when it recognises ``spelling``."""
    def render(glyph):
        drawing = grotesque.render(glyph)
        if spelling not in read(glyph):
            return drawing
        return dataclasses.replace(drawing, contours=tuple(
            tuple(tuple((x + 3.0, y) for x, y in cubic) for cubic in contour)
            for contour in drawing.contours))
    return render


@pytest.mark.parametrize("kind", sorted(_SPELLINGS))
def test_a_renderer_keyed_on_any_spelling_is_caught(glyphs, kind):
    read = _SPELLINGS[kind]
    glyph = next(g for g in glyphs if read(g))
    spelling = sorted(read(glyph), key=repr)[0]
    with pytest.raises(AssertionError):
        assert_identity_blind(_cheat(read, spelling), [glyph])


def test_the_honest_renderer_passes_over_the_whole_corpus(glyphs):
    assert_identity_blind(grotesque.render, glyphs)


def test_no_spelling_survives_and_the_skeleton_is_unchanged(glyphs):
    for glyph in glyphs:
        other = renamed(glyph)
        for kind, read in _SPELLINGS.items():
            assert not read(glyph) & read(other), (glyph.name, kind)
        assert glyph.segments == tuple(
            dataclasses.replace(new, id=old.id, parent_edge=old.parent_edge,
                                start=old.start, end=old.end)
            for old, new in zip(glyph.segments, other.segments))
        assert sorted(j.position for j in other.junctions) \
            == sorted(j.position for j in glyph.junctions)
        assert sorted(c.type for c in other.counters) \
            == sorted(c.type for c in glyph.counters)
