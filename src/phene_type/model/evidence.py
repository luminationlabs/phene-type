"""Evidence tags: the v2 grammar that binds a number to the wide corpus.

§6.2::

    evidence: invariant(<measure>, value: <v> [, domain: <d>] [, note: "<...>"])
            | norm(<measure>, class: <class key>, value: <v> [, domain: <d>])
            | free(<measure>)                    # tunable admission only
            | sample("<sample summary>")
            | default                            # a coarse seed; style may move it
            | provisional("<what measurement settles it>")

This module parses and types the tag.  It does **not** check it: existence,
verdict, value tolerance, domain and subject binding are
:mod:`phene_type.schema.evidence_check`'s five dimensions, because they need
``refdata/wide/verdicts.json`` and ``refdata/wide/domains.json``.

Three container shapes are legal wherever an ``evidence:`` key appears
(§2.1, §8.6):

``evidence: default``
    one tag, covering the whole placement;
``evidence: [sample("..."), invariant(m, value: 0.9)]``
    several tags on one claim (eight cites its ratio in two domains);
``evidence: {h: sample("..."), v: default}``
    the per-axis map form, when the two axes are justified differently.

A tag in a YAML **comment** is not a tag and carries nothing; the §10.7
linter reports comment-only justification separately.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Mapping

from phene_type.model.errors import SchemaError
from phene_type.model.expr import Call, Name, Number, Text, parse_expr

__all__ = [
    "EVIDENCE_KINDS",
    "INVARIANT_ALIAS",
    "Evidence",
    "SANS_STYLES",
    "SERIF_AXIS",
    "SERIF_STYLES",
    "STYLES",
    "STYLE_CLASSES",
    "class_of",
    "parse_evidence",
    "parse_evidence_field",
]

#: The closed set of evidence heads (§6.2, ).
#:
#: The universal class is spelled ``universal`` rather than ``invariant``:
#: IDENTITY is structural and number-free, while a UNIVERSAL NORM is a numeric
#: fact every observed face draws (§3.1).  The verdict vocabulary of
#: the bound artifact (INVARIANT / BANDED / FREE) is unchanged, because those
#: are population statistics with a fixed operational definition.
EVIDENCE_KINDS = ("default", "free", "norm", "provisional", "sample",
                  "universal")
#: The v2 spelling of the universal class, **retired**: it conflated the
#: number-free identity claim with the numeric one, so a corpus that writes
#: ``invariant(...)`` is refused by name.
INVARIANT_ALIAS = "invariant"
#: THE TWO AXES a face or a genome declares.  The serif axis is a yes/no
#: question and is spelled as one
#: (``serif: true|false``); its two answers have the trade's names, and those
#: are the words a CLASS KEY spells.
SERIF_AXIS = ("sans", "serif")
#: The style axis, per side of the serif axis: the trade's own style words.
SANS_STYLES = ("geometric", "grotesque", "humanist")
SERIF_STYLES = ("didone", "old-style", "slab", "transitional")
#: Every style either side admits.  A style word is unique across the two
#: sides, so it never has to be read together with ``serif:`` to be
#: understood -- but the two stay separate FIELDS, because "does it have
#: serifs" and "which tradition does it draw in" are separate questions, only
#: the first decides a bound class, and a field that answered both would
#: hide the crossing.
STYLES = tuple(sorted(SANS_STYLES + SERIF_STYLES))

#: The wide corpus's four CLASSES (§6.3) -- the cells of the two axes at the
#: BOUND (pooled-serif) grain, and the keys of every ``classes:`` block, every
#: class table and every ``norm(<measure>, class: ...)`` tag.
#:
#: A key carries ONE SLOT PER AXIS THE GRAIN RESOLVES.  The bound grain
#: resolves the style axis for a sans and pools it for a serif, so the three
#: sans classes are two slots wide and ``serif`` is one -- and the key says
#: which, instead of a reader having to know.  Per-style serif norms await a
#: wider confirmation; when one lands the key grows its second slot,
#: ``serif/old-style``.
#:
#: NOTHING DECLARES ONE.  A class is derived from the two axes by
#: :func:`class_of`, and by that function alone.
STYLE_CLASSES = ("sans/geometric", "sans/grotesque", "sans/humanist",
                 "serif")


def class_of(serif: bool, style: str) -> str:
    """The population CLASS the two axes name, at the bound grain."""
    return "serif" if serif else f"sans/{style}"


@dataclass(frozen=True)
class Evidence:
    """One parsed evidence tag.

    ``kind`` is one of :data:`EVIDENCE_KINDS`.  ``measure`` names a row of
    ``refdata/wide/verdicts.json`` for the three measure-bound kinds;
    ``value`` is the asserted value that F5 tests against the row's mean and
    tolerance; ``style_class`` is ``norm``'s class row; ``domain`` is the
    domain the citing construct claims; ``note`` records a declared
    coincidence; ``text`` is the prose payload of ``sample`` / ``provisional``.
    """

    kind: str
    measure: str | None = None
    value: float | None = None
    style_class: str | None = None
    domain: str | None = None
    note: str | None = None
    text: str | None = None
    source: str = ""
    #: True when the tag was SYNTHESIZED by the join from
    #: an ``observed(...)`` citation rather than authored in the file.  F5
    #: checks it exactly as it checks an authored tag; F10 does not count its
    #: value, because no numeral for it appears in the description.
    joined: bool = False

    def __str__(self) -> str:
        return self.source

    @property
    def is_measure_bound(self) -> bool:
        """Does this tag name a wide-corpus row (so F5 can re-check it)?"""
        return self.kind in ("universal", "norm", "free")

    @property
    def justifies_off_grid(self) -> bool:
        """§10.7: which tags make a literal off the 0.05 grid legal.

        ``invariant``/``norm``/``sample`` record a measured fact.  ``default``
        is by definition a coarse seed and cannot justify a fine number;
        ``provisional`` names an unknown, which the F6 column counts but which
        does not license precision; ``free`` is the tunable admission tag.
        """
        return self.kind in ("universal", "norm", "sample")


def _number(expr: object, where: str) -> float:
    if not isinstance(expr, Number):
        raise SchemaError(f"{where}: expected a number, got {expr!r}")
    return expr.value


def _text(expr: object, where: str) -> str:
    if not isinstance(expr, Text):
        raise SchemaError(f"{where}: expected a quoted string, got {expr!r}")
    return expr.value


def _name(expr: object, where: str) -> str:
    if isinstance(expr, Name):
        return expr.text
    raise SchemaError(f"{where}: expected a name, got {expr!r}")


def _one(value: object, where: str) -> Evidence:
    """Parse a single evidence scalar."""
    if not isinstance(value, str):
        raise SchemaError(f"{where}: an evidence tag is a string, got "
                          f"{type(value).__name__}")
    text = value.strip()
    expr = parse_expr(text, where=where)
    if isinstance(expr, Name):
        if expr.text != "default":
            raise SchemaError(
                f"{where}: unknown evidence tag {text!r}; the bare forms are "
                f"'default' and the calls {sorted(k for k in EVIDENCE_KINDS if k != 'default')}")
        return Evidence(kind="default", source=text)
    if not isinstance(expr, Call):
        raise SchemaError(f"{where}: unknown evidence tag {text!r}")
    head = expr.head
    if head == INVARIANT_ALIAS:
        raise SchemaError(
            f"{where}: the evidence class {INVARIANT_ALIAS}(...) is retired "
            f"(batch 15).  v2's `invariant` conflated two "
            f"things: number-free IDENTITY, which is carried by the structural "
            f"layer and needs no citation, and the numeric UNIVERSAL NORM every "
            f"observed face draws.  Write universal(<measure>) -- value-free, "
            f"with the claimed value on its ledger row")
    if head not in EVIDENCE_KINDS:
        raise SchemaError(f"{where}: unknown evidence kind {head!r}; allowed are "
                          f"{list(EVIDENCE_KINDS)}")
    if head == "default":
        raise SchemaError(f"{where}: 'default' takes no arguments")

    if head == "provisional":
        # §1.5: a provisional gains a KEY -- the settling measurement §6.2
        # already required it to describe is now named, and the name is the
        # ledger key its neutral sits under.
        if expr.keywords or not 1 <= len(expr.positional) <= 2:
            raise SchemaError(f"{where}: provisional(<measure>, \"<prose>\") "
                              f"names the probe that settles it and says what "
                              f"it would settle (§1.5)")
        if len(expr.positional) == 2:
            key = _name(expr.positional[0], f"{where}/provisional")
            payload = _text(expr.positional[1], f"{where}/provisional")
        else:
            key = None
            payload = _text(expr.positional[0], f"{where}/provisional")
        if not payload.strip():
            raise SchemaError(f"{where}: provisional(...) needs a non-empty "
                              f"summary; an empty provisional explains nothing")
        return Evidence(kind="provisional", measure=key, text=payload,
                        source=text)
    if head == "sample":
        # A block-level sample warrant inlines its measurement text --
        # sample("<prose>").  The bare-key form, sample(<row-key>), named a
        # ledger row of the `sample` kind, which is retired
        # (FACT3-RETIREMENT §7), so a key here would warrant nothing and is
        # refused rather than parsed.
        if len(expr.positional) != 1 or expr.keywords:
            raise SchemaError(f"{where}: sample(...) takes exactly one quoted "
                              f"string")
        item = expr.positional[0]
        if isinstance(item, Name):
            raise SchemaError(f"{where}: sample({item.text}) names a ledger row, "
                              f"but the sample kind is retired -- cite the row "
                              f"with observed({item.text}) or inline the text")
        payload = _text(item, f"{where}/sample")
        if not payload.strip():
            raise SchemaError(f"{where}: sample(...) needs a non-empty summary; "
                              f"an empty sample explains nothing")
        return Evidence(kind="sample", text=payload, source=text)
    # measure-bound kinds
    if len(expr.positional) != 1:
        raise SchemaError(f"{where}: {head}(...) names exactly one measure as its "
                          f"first argument")
    measure = _name(expr.positional[0], f"{where}/{head}")
    allowed = {"universal": ("value", "domain", "note"),
               "norm": ("value", "domain", "class", "note"),
               "free": ()}[head]
    unknown = sorted(set(expr.keywords) - set(allowed))
    if unknown:
        raise SchemaError(f"{where}: {head}(...) has unknown argument(s) {unknown}; "
                          f"allowed are {sorted(allowed)}")
    if head == "norm" and "value" not in expr.keywords:
        raise SchemaError(f"{where}: {head}({measure}) must state 'value:' -- a "
                          f"verdict string alone checks nothing (B3)")
    if head == "norm" and "class" not in expr.keywords:
        raise SchemaError(f"{where}: norm({measure}) must state 'class:' -- a class "
                          f"norm is a row, not a grand mean")
    style_class = None
    if "class" in expr.keywords:
        style_class = _name(expr.keywords["class"], f"{where}/class")
        if style_class not in STYLE_CLASSES:
            raise SchemaError(f"{where}: unknown style class {style_class!r}; "
                              f"allowed are {list(STYLE_CLASSES)}")
    return Evidence(
        kind=head,
        measure=measure,
        value=(_number(expr.keywords["value"], f"{where}/value")
               if "value" in expr.keywords else None),
        style_class=style_class,
        domain=(_name(expr.keywords["domain"], f"{where}/domain")
                if "domain" in expr.keywords else None),
        note=(_text(expr.keywords["note"], f"{where}/note")
              if "note" in expr.keywords else None),
        source=text,
    )


def parse_evidence(value: object, *, where: str) -> tuple[Evidence, ...]:
    """Parse an ``evidence:`` value that is one tag or a list of tags."""
    if isinstance(value, list):
        if not value:
            raise SchemaError(f"{where}: an empty evidence list claims nothing")
        return tuple(_one(item, f"{where}[{index}]")
                     for index, item in enumerate(value))
    return (_one(value, where),)


def parse_evidence_field(value: object, *, axes: tuple[str, ...], where: str
                         ) -> Mapping[str, tuple[Evidence, ...]]:
    """Parse an ``evidence:`` field into a per-axis map.

    A map keyed by the placement's own axes is the per-axis form; anything
    else is one claim covering every axis of the placement (§2.1).
    """
    if isinstance(value, dict):
        unknown = sorted(set(value) - set(axes))
        if unknown:
            raise SchemaError(f"{where}: evidence map has unknown axis key(s) "
                              f"{unknown}; this placement's axes are {list(axes)}")
        return {axis: parse_evidence(item, where=f"{where}/{axis}")
                for axis, item in value.items()}
    tags = parse_evidence(value, where=where)
    return {axis: tags for axis in axes}
