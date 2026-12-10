#!/usr/bin/env python3
"""The `names` lint: check every authored name against ``docs/GLOSSARY.md``.

The glossary is the vocabulary: a token in a fenced-code cell of one of its
tables is KNOWN, and a token on a row the glossary marks DIVERGENT is
DISCOURAGED.  Every node, edge and counter id in ``corpus/``, every ledger row
key, every measure name, every registry key -- and **the two axes' own
vocabularies** -- is split on ``_`` and ``.`` and checked against that.

THE TWO AXES.  A face carries a serif axis and a style axis, and the words
those axes take are authored names like any other: a new style value the
glossary does not carry is exactly the kind of unglossed name this lint exists
to surface.  So the walk reads ``refdata/fonts.yaml`` and reports the distinct
``style:`` and ``substyle:`` values, plus the serif axis's two answers, under
the surfaces ``style-axis``, ``substyle`` and ``serif-axis``.  They are glossed
in ``docs/GLOSSARY.md`` §12.1.

KNOWN is every token the glossary writes in a fenced-code span anywhere.
DISCOURAGED is read from ONE table -- the numbered "ours -> theirs" summary of
GLOSSARY §15 -- because that table is the decision list and every other
DIVERGENT mention in the document is prose about it.  A suffix term
(``_over_cap``) or a dotted one (``junction.confluence``) matches a whole
name; a bare word matches a token, so the lint sees the WORD and not the SENSE --
``role: loop`` is reported under ``form: ring``'s row, and the finding text says
which.  A trailing index is enumeration, not vocabulary (``arm1``, ``d2``).

**Report-only, always.**  It never edits, never fails a build and has no
``--gate``: gating is a separate decision, and this file's job is to count
down, not to stop a build.

**The retired-block surface.**  ``meets:`` is the one block for one member's
end at a meeting, and :func:`retired_blocks` reports any of
the four edge keys it replaced -- ``attach:``, ``springs:``, ``departs:``,
``roots:`` -- or the retired junction kind ``confluence``, still written in a
corpus file.  It is a separate walk from the name surfaces for
``grammar_heads``'s reason: these are KEYWORDS, and putting ``attach`` in the
glossary's DIVERGENT table would fire on ``bowl.attach_inset`` and on
``g_link_root_height``.  ``docs/GLOSSARY.md`` §8.2 glosses ``meets``, ``seat``,
``rail``, ``along`` and ``gap`` and marks all five retirements.

**The two domain heads**, ``ink(...)`` and ``axis(...)``: every coordinate
states which of ARCHITECTURE §3.4's two readings it is in, and the two words
are keywords rather than names.  They need no surface of their own here -- the
loader refuses a coordinate without a domain outright
(``placement-without-domain``) and refuses a wrapper that restates the reading
its argument already carries (``domain-longhand``), so there is nothing left
for a report-only lint to count.  What this file does carry is the NAME
consequence: ``ink`` and ``axis`` join the reserved names a landmark may not
take, and both are glossed in ``docs/GLOSSARY.md`` §8.3.

**The citation surface.**  ``dof(<feature>)`` is the corpus's one citation
form, and :func:`grammar_heads` reports any of the nine retired heads still
written at a placement.  It is a separate walk from the name surfaces on
purpose: a head is a keyword, and putting ``control`` in the glossary's
DIVERGENT table would fire on 44 honest ``*_control`` ledger row keys.
``universal(...)`` inside ``asserts:`` is exempt -- that is the one
block-level claim that is kept.

**This is ADVISORY.**  It prints what it finds and exits 0; pass ``--strict``
to make a finding fail, which is for someone deliberately holding a count down,
not for CI.  The discouraged list is the glossary's own "ours -> theirs" rows,
so it rises when a new name diverges from the trade; the unknown list is every
token the glossary does not gloss, which is a reading list rather than a
defect list.

Usage::

    python tools/lint_names.py            # the report, exit 0
    python tools/lint_names.py --strict    # exit 1 if anything is found
    python tools/lint_names.py --json     # machine-readable
"""
from __future__ import annotations

import argparse
import collections
import json
import re
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[1]
SPLIT = re.compile(r"[._\-@]+")
#: ``@`` joins a glyph to the alternate a two-subject measure is read on
#: (``a@double_storey_vs_b_bowl_left_delta``, NOMENCLATURE §8.2 rule 4).
#: It separates two vocabulary tokens like ``_`` and ``.`` do.
CODE = re.compile(r"`([^`]+)`")
#: A numbered row of the glossary's "ours -> theirs" summary table (§15).
ROW = re.compile(r"^\|\s*\d+\s*\|(?P<ours>[^|]*)\|(?P<theirs>[^|]*)\|")


def vocabulary() -> tuple[set[str], dict[str, str]]:
    """(known tokens, discouraged term -> the trade's word)."""
    known: set[str] = set()
    bad: dict[str, str] = {}
    for line in (REPO / "docs" / "GLOSSARY.md").read_text().splitlines():
        for cell in CODE.findall(line):
            known.update(t for t in SPLIT.split(cell.strip("$: ")) if t)
        row = ROW.match(line)
        if row:
            theirs = re.sub(r"[*`]", "", row.group("theirs")).strip()
            for cell in CODE.findall(row.group("ours")):
                term = cell.strip("$: ").split(": ")[-1].rstrip(":")
                bad.setdefault(term, theirs[:80])
    return known, bad


def offends(term: str, name: str, tokens: list[str]) -> bool:
    """Does ``name`` use ``term``?"""
    if term.startswith("_") or "." in term:
        return name.endswith(term) or name == term
    if "_" in term or "-" in term:
        return term in name
    return term in tokens


def subjects() -> set[str]:
    """Glyph names: they are measure subjects, never vocabulary."""
    out = {p.stem for p in (REPO / "corpus").rglob("*.yaml")}
    return out | {s.lower() for s in out} | {"font", "digits", "cross", "vs"}


def names() -> list[tuple[str, str]]:
    """Every authored name, as (surface, name)."""
    out: list[tuple[str, str]] = []
    for path in sorted((REPO / "corpus").rglob("*.yaml")):
        doc = yaml.safe_load(path.read_text()) or {}
        for alternate in (doc.get("alternates") or {}).values():
            for group in ("nodes", "edges", "counters"):
                for name in (alternate.get(group) or {}):
                    out.append((f"corpus/{group}", name))
    ledger = yaml.safe_load((REPO / "observations" / "observed.yaml").read_text())
    out += [("ledger", key) for key in (ledger.get("observations") or {})]
    domains = json.loads((REPO / "refdata" / "wide" / "domains.json").read_text())
    out += [("measure", key) for key in domains["measures"]]
    params = yaml.safe_load((REPO / "corpus" / "params.yaml").read_text()) or {}
    for role, block in params.items():
        out += [("registry", f"{role}.{key}") for key in (block or {})]
    out += axis_words()
    return out


def axis_words() -> list[tuple[str, str]]:
    """The TWO AXES' vocabularies, from the manifest.

    The serif axis's two answers are fixed by the engine (``sans`` / ``serif``,
    the words a class key spells); the style axis's and the descriptive
    substyle's are whatever the population's own labelling carries, which is
    the point -- a face fetched with a new style word shows up here.
    """
    manifest = yaml.safe_load(
        (REPO / "refdata" / "fonts.yaml").read_text()) or {}
    faces = manifest.get("fonts") or []
    out = [("serif-axis", word) for word in ("sans", "serif")]
    out += [("style-axis", w) for w in
            sorted({str(f["style"]) for f in faces if f.get("style")})]
    out += [("substyle", w) for w in
            sorted({str(f["substyle"]) for f in faces if f.get("substyle")})]
    return out


#: The citation heads that RETIRED from the corpus when ``dof(<feature>)``
#: became its one citation form.  Six of them
#: named a ledger row at a placement -- which is what made the corpus depend
#: on the ledger's namespace -- and three more were audit-only warrants that
#: moved to the binding table with them.  ``universal(...)`` is the exception:
#: ``asserts:`` is the corpus's one block-level claim, it names a POPULATION
#: measure rather than a ledger row, and `docs/BOUNDARIES.md` §2 rule 1 puts
#: that claim in the corpus -- so it is skipped where it sits, and reported
#: anywhere else.
RETIRED_HEADS = ("control", "free", "norm", "observed", "provisional",
                 "sample", "seed", "tunable", "universal")
#: Where ``universal(...)`` is still the right word.
CLAIM_BLOCK = "asserts"

#: The four edge BLOCK keys ``meets:`` replaced, and the junction KIND it
#: retired, each with the spelling that says the same thing now.  A second
#: grammar surface beside :data:`RETIRED_HEADS` and for the same reason -- these
#: are keywords, not names, and ``attach``/``roots``/``confluence`` all appear
#: in honest names elsewhere (``bowl.attach_inset``, ``g_link_root_height``,
#: the prose of every record).  What is discouraged is
#: the KEY IN A CORPUS FILE, so that is what is looked for.
#:
#: The loader refuses all five outright (``_RETIRED_EDGE_BLOCKS``, and
#: ``confluence`` is off ``JUNCTION_KINDS``), so zero here is not merely the
#: resting state -- it is the only state a loadable corpus can be in.  It is
#: counted anyway, on ``grammar_heads``'s own ground: a report-only census that
#: reads the FILE cannot be routed around by a loader change.
RETIRED_BLOCKS = {
    "attach": "meets: {at: band(<host>, inset: <dof>)}",
    "springs": "meets: {at:, host:, tangent: true}",
    "departs": "meets: {at:, host:, angle: $<role>.<param>}",
    "roots": "meets: {at:, host:, seat: rail}",
}
#: The one retired junction KIND, checked as a value rather than as a key.
RETIRED_JUNCTION_KIND = "confluence"

#: The two plane words a ``finish:`` may not name, and the spelling that
#: says the same thing.  A third grammar surface, on the same ground as
#: :data:`RETIRED_BLOCKS`: ``horizontal`` and ``perpendicular`` are honest
#: words elsewhere -- ``angle: horizontal`` is how E's middle arm is drawn, and
#: ``perpendicular`` is what ``shear_reference`` resolves to and what a genome
#: may still name -- so what is discouraged is the VALUE OF A ``plane:`` KEY,
#: which is what is looked for.  The loader refuses both by name; this reads
#: the file, so a loader change cannot route around it.
REFUSED_PLANES = {
    "horizontal": "on(<metric line>) -- say which line",
    "perpendicular": "cross-stroke",
}

#: The retired width block key, and the 30 ordinal tier names it was keyed by.
#: A fourth grammar surface, on the same ground as :data:`RETIRED_BLOCKS`: a
#: width is said three ways now (``like(<glyph>)``, ``{cluster: <name>}``,
#: ``dof(<name>)``) and none of them is a rank.  The loader refuses
#: ``proportion:`` by name; this reads the FILE, so a loader change cannot
#: route around it, and it also catches a tier name written anywhere else --
#: a genome key, a fixture, a source spec.
RETIRED_WIDTH_KEY = "proportion"
RETIRED_TIERS = tuple([f"body_{i:02d}" for i in range(1, 20)]
                      + [f"cap_body_{i:02d}" for i in range(1, 12)])


#: Why each retired grammar surface is retired, for the report line.
RETIRED_REASONS = {
    "attach": "retired: meeting is said once, in `meets:`",
    "springs": "retired: meeting is said once, in `meets:`",
    "departs": "retired: meeting is said once, in `meets:`",
    "roots": "retired: meeting is said once, in `meets:`",
    "junction": "retired: the confluence kind is a `meets: seat:`",
    "plane": "retired: say on(<metric line>) or cross-stroke",
    "proportion": ("retired: a width is `like(<glyph>)`, "
                   "`{cluster: <name>}` or `dof(<name>)`"),
    "tier": ("retired: an ordinal tier is one genome's ladder position, "
             "and that ladder was measured inverting"),
}


def grammar_heads() -> dict[str, list[str]]:
    """Every retired citation head still written in the corpus, by head.

    A GRAMMAR surface rather than a NAME one, and it needs its own walk for a
    reason: the heads are keywords, not names, and putting them in the
    glossary's DIVERGENT table would fire on every ``*_control`` ledger row
    key -- 44 honest names wearing a retired keyword's spelling.  What is
    discouraged is the HEAD AT A PLACEMENT, so that is what is looked for.

    Zero is the resting state: no citation site writes a retired head, so
    any hit here is a new one.
    """
    out: dict[str, list[str]] = collections.defaultdict(list)

    def walk(node, path, where):
        if isinstance(node, dict):
            for key, value in node.items():
                if key == CLAIM_BLOCK:
                    continue                       # the one claim that stays
                walk(value, f"{path}/{key}", where)
        elif isinstance(node, list):
            for index, value in enumerate(node):
                walk(value, f"{path}/{index}", where)
        elif isinstance(node, str):
            for head in RETIRED_HEADS:
                if re.search(rf"\b{head}\(", node):
                    out[head].append(f"{where}{path}")

    for path in sorted((REPO / "corpus").rglob("*.yaml")):
        doc = yaml.safe_load(path.read_text()) or {}
        walk(doc, "", path.relative_to(REPO / "corpus").as_posix())
    return dict(out)


def retired_blocks() -> dict[str, list[str]]:
    """Every retired edge block key, and the retired junction kind, still written.

    ``meets:`` is one block for what was said six ways (DSL-REVIEW §2.2),
    and the five spellings it replaced are keywords the corpus may not write
    any more.  Reported by SITE, like :func:`grammar_heads`, so a file that
    still carries one is named rather than counted.

    :data:`REFUSED_PLANES` adds the two plane words a ``finish:`` may not
    name, for the same reason and by the same reading.

    :data:`RETIRED_TIERS` adds the retired ``proportion:`` key and the 30
    ordinal tier names.  A tier name is the one kind of name this project has
    retired for what it CLAIMED rather than for how it was spelled: a rank is
    one genome's number wearing a class's name, and that ordering was measured
    inverting (DSL-REVIEW §4.3).
    """
    out: dict[str, list[str]] = collections.defaultdict(list)

    def walk(node, path, where):
        if isinstance(node, dict):
            for key, value in node.items():
                if key in RETIRED_BLOCKS and isinstance(value, dict):
                    out[f"{key}:"].append(f"{where}{path}/{key}")
                if key == "junction" and value == RETIRED_JUNCTION_KIND:
                    out[f"junction: {RETIRED_JUNCTION_KIND}"].append(
                        f"{where}{path}/{key}")
                if key == "plane" and value in REFUSED_PLANES:
                    out[f"plane: {value}"].append(f"{where}{path}/{key}")
                if key == RETIRED_WIDTH_KEY:
                    out[f"{RETIRED_WIDTH_KEY}:"].append(f"{where}{path}/{key}")
                if isinstance(value, str) and value in RETIRED_TIERS:
                    out[f"tier {value}"].append(f"{where}{path}/{key}")
                walk(value, f"{path}/{key}", where)
        elif isinstance(node, list):
            for index, value in enumerate(node):
                walk(value, f"{path}/{index}", where)

    for path in sorted((REPO / "corpus").rglob("*.yaml")):
        doc = yaml.safe_load(path.read_text()) or {}
        walk(doc, "", path.relative_to(REPO / "corpus").as_posix())
    return dict(out)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--strict", action="store_true",
                    help="exit 1 when anything is found (default: advisory)")
    args = ap.parse_args()
    known, bad = vocabulary()
    skip = subjects()
    unknown: dict[str, list[str]] = collections.defaultdict(list)
    discouraged: dict[str, list[str]] = collections.defaultdict(list)
    for head, sites in grammar_heads().items():
        discouraged[f"{head}(...)"] = sites
    for block, sites in retired_blocks().items():
        discouraged[block] = sites
        bad.setdefault(block, RETIRED_REASONS.get(
            block.split(":")[0] if block.endswith(":") else block.split()[0],
            "retired -- see docs/GLOSSARY.md"))
        bad[f"{head}(...)"] = ("retired: at a placement the corpus "
                               "cites dof(<feature>), and the row is "
                               "observations/bindings.yaml's")
    for surface, name in names():
        # a trailing index is enumeration, not vocabulary: arm1, d2, arch2.
        tokens = [t.rstrip("0123456789") or t for t in SPLIT.split(name) if t]
        for term in bad:
            if offends(term, name, tokens):
                discouraged[term].append(f"{surface}:{name}")
        for token in tokens:
            if token in skip or token.isdigit() or token in known:
                continue
            unknown[token].append(f"{surface}:{name}")
    if args.json:
        print(json.dumps({"discouraged": discouraged, "unknown": unknown},
                         indent=1, sort_keys=True))
        return 1 if args.strict and (discouraged or unknown) else 0
    print(f"names lint (advisory): {len(discouraged)} discouraged term(s), "
          f"{len(unknown)} unknown token(s)")
    advice = "name it in docs/GLOSSARY.md, or use the trade's word"
    for label, found in (("DISCOURAGED", discouraged), ("UNKNOWN", unknown)):
        for term, where in sorted(found.items(), key=lambda kv: -len(kv[1])):
            why = bad[term] if label[0] == "D" else advice
            print(f"  {label:11} {term!r} x{len(where)} -- {why}\n"
                  f"              e.g. {', '.join(sorted(where)[:3])}")
    if not args.strict:
        print("advisory: nothing here fails a build; --strict to exit 1")
    return 1 if args.strict and (discouraged or unknown) else 0


if __name__ == "__main__":
    raise SystemExit(main())
