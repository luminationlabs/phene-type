"""Identity blindness: one glyph, every spelling changed, nothing else.

ARCHITECTURE §7.3 forbids a renderer to read which character it is drawing.
The test of that is to hand it the same skeleton spelt differently and ask for
the same drawing.  The test is only as strong as the renaming: a renderer that
keys on a counter's id passes a test that renames only segment ids.  So the
renaming lives here, once, and renames **every** identity-bearing string in
:mod:`phene_type.model.resolved`:

* the glyph's ``name`` and ``codepoint``;
* every ``Segment.id`` and ``parent_edge`` (the pieces of one edge keep one
  parent edge), and the node ids in ``start`` / ``end``;
* every ``Junction.id`` and each member's ``segment``;
* every ``Terminal.id`` and its ``segment``;
* every ``Counter.id``, each boundary span's ``segment`` and the node ids in
  ``opening``.

Node ids are one namespace -- a junction or terminal id is the node a segment
starts or ends at -- so they are renamed through one map.  The new spellings
sort in the reverse of the old ones, and the sequences the resolver sorts by id
(junctions, terminals, counters) are re-sorted, so the renamed glyph keeps the
resolver's ordering contract and a renderer that iterates them in the order
given sees them in a different order.  ``segments`` stay in declaration order:
that is an index, not a spelling.

What is NOT renamed is structure: ``role``, ``form``, ``kind``, ``style``,
``type``, ``faces``, ``which_end``, ``shear_reference``, the style mappings'
keys.  :data:`FIELDS` classifies every field of every record, and
``tests/test_renaming.py`` fails when a record gains a field nobody has
classified.
"""

from __future__ import annotations

import dataclasses
from typing import Callable, Iterable

from phene_type.model.resolved import ResolvedGlyph

__all__ = ["FIELDS", "assert_identity_blind", "renamed"]

#: Every field of every record a renderer is handed: ``"spelling"`` (renamed
#: here) or ``"structure"`` (kept).
FIELDS: dict[str, dict[str, str]] = {
    "ResolvedGlyph": {
        "name": "spelling", "codepoint": "spelling", "frame": "structure",
        "segments": "structure", "junctions": "structure",
        "terminals": "structure", "counters": "structure",
        "style": "structure"},
    "Segment": {
        "id": "spelling", "parent_edge": "spelling", "start": "spelling",
        "end": "spelling", "role": "structure", "form": "structure",
        "centerline": "structure", "style": "structure",
        "taper": "structure", "seat": "structure", "order": "structure"},
    "Junction": {
        "id": "spelling", "kind": "structure", "position": "structure",
        "members": "structure", "style": "structure"},
    "JunctionMember": {
        "segment": "spelling", "which_end": "structure",
        "tangent_deg": "structure", "stop": "structure"},
    "Terminal": {
        "id": "spelling", "segment": "spelling", "style": "structure",
        "position": "structure", "direction_deg": "structure",
        "shear_reference": "structure", "shear_angle_deg": "structure",
        "which_end": "structure", "swell": "structure"},
    "Counter": {
        "id": "spelling", "opening": "spelling", "type": "structure",
        "boundary": "structure", "opening_chord": "structure",
        "faces": "structure"},
    "BoundarySpan": {
        "segment": "spelling", "t0": "structure", "t1": "structure",
        "side": "structure"},
    "StyleSlice": {
        "stem_width": "structure", "contrast": "structure",
        "params": "structure", "counters": "structure",
        "renderer_params": "structure", "dot_stem": "structure",
        "stress": "structure"},
    "TaperProfile": {
        "ratio": "structure", "tent": "structure", "at_start": "structure",
        "s0": "structure", "s1": "structure"},
}


def _reversed_names(old: Iterable[str], prefix: str) -> dict[str, str]:
    """New names for ``old`` that sort in the reverse order and share no
    spelling with any old one."""
    ordered = sorted(set(old))
    width = len(str(len(ordered)))
    return {name: f"~{prefix}{len(ordered) - 1 - index:0{width}d}"
            for index, name in enumerate(ordered)}


def renamed(glyph: ResolvedGlyph) -> ResolvedGlyph:
    """``glyph`` with every identity-bearing string consistently renamed."""
    segment = _reversed_names((s.id for s in glyph.segments), "segment")
    edge = _reversed_names((s.parent_edge for s in glyph.segments), "edge")
    node = _reversed_names(
        [n for s in glyph.segments for n in (s.start, s.end) if n is not None]
        + [j.id for j in glyph.junctions] + [t.id for t in glyph.terminals]
        + [n for c in glyph.counters for n in c.opening], "node")
    counter = _reversed_names((c.id for c in glyph.counters), "counter")

    def node_of(name: str | None) -> str | None:
        return None if name is None else node[name]

    segments = tuple(dataclasses.replace(
        s, id=segment[s.id], parent_edge=edge[s.parent_edge],
        start=node_of(s.start), end=node_of(s.end)) for s in glyph.segments)
    junctions = tuple(sorted((dataclasses.replace(
        j, id=node[j.id], members=tuple(
            dataclasses.replace(m, segment=segment[m.segment])
            for m in j.members)) for j in glyph.junctions),
        key=lambda j: j.id))
    terminals = tuple(sorted((dataclasses.replace(
        t, id=node[t.id], segment=segment[t.segment])
        for t in glyph.terminals), key=lambda t: t.id))
    counters = tuple(sorted((dataclasses.replace(
        c, id=counter[c.id],
        boundary=tuple(dataclasses.replace(b, segment=segment[b.segment])
                       for b in c.boundary),
        opening=tuple(node[n] for n in c.opening))
        for c in glyph.counters), key=lambda c: c.id))
    codepoint = 0xF0000 if glyph.codepoint != 0xF0000 else 0xF0001
    return dataclasses.replace(
        glyph, name="~renamed", codepoint=codepoint,
        segments=segments, junctions=junctions, terminals=terminals,
        counters=counters)


def assert_identity_blind(render: Callable, glyphs: Iterable[ResolvedGlyph]
                          ) -> None:
    """``render`` draws every glyph exactly as it draws it renamed.

    Compares the contours, the advance and the declared closed counters;
    raises ``AssertionError`` naming the first glyph that differs.
    """
    for glyph in glyphs:
        a, b = render(glyph), render(renamed(glyph))
        assert a.contours == b.contours, f"{glyph.name}: contours differ"
        assert a.advance == b.advance, f"{glyph.name}: advance differs"
        assert a.closed_counters == b.closed_counters, \
            f"{glyph.name}: declared closed counters differ"
