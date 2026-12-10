#!/usr/bin/env python3
"""The ``font-tables`` batch: the two dials a face states in its TABLES.

Exactly two of the thirty-odd genome dials that carry no measured row are
stated as rows here:

    space_advance_over_em     <- genome `spacing.word_space`
    kern_max_over_em          <- genome `kerning.max`

WHY THIS PROBE READS NO INK
---------------------------
Every probe in ``tools/regenerate_evidence.py``'s ``ORDER`` before this one
reads OUTLINES: it rasterises or scans a glyph and locates a feature in the
ink.  Neither dial here is a feature of ink.  A word space has no ink by
definition, and a kern is not a shape at all -- both are **statements a face
makes in its own tables**, and the honest instrument for them is the table,
read directly.  So this tool has no scan band, no smoothing window and no
locator, and therefore no ``merge_factor`` / ``samples`` / ``plateau_frac`` to
pre-register.  That is the whole of its method risk: there is nothing between
the table and the number.

THE TWO READINGS
----------------
``space_advance_over_em``
    ``hmtx`` advance of the glyph the best cmap maps ``U+0020`` to, over
    ``head.unitsPerEm``.  The dial's own unit: ``build.otf.word_space_advance``
    is ``word_space x upm``, so the em is the denominator and no other
    denominator is available to the dial.

``kern_max_over_em``
    ``max over pairs of abs(kern) / unitsPerEm``, over every kern the face
    states for an ordered pair: GPOS's ``kern`` feature resolved through
    ``Extension`` to ``PairPos`` (both subtable formats), unioned with the
    legacy ``kern`` table's format-0 subtables.  The value taken is
    ``Value1.XAdvance`` -- the adjustment a shaper adds to the FIRST glyph's
    advance, which is exactly what ``KerningPolicy.cap(upm)`` caps.

THE REPERTOIRE GUARD, pre-registered
------------------------------------
Only pairs BOTH of whose glyphs are reachable from a codepoint THIS CORPUS
draws are counted (:func:`corpus_repertoire`, read from the loader and never
restated here).  ``kerning.max`` clamps the kerns this engine emits and this
engine only kerns what it draws; a cap measured over pairs it cannot form --
a Cyrillic pair, a ligature, a mark -- would be a cap on somebody else's
problem.  This is the one narrowing of "max over pairs", and it is stated
before the run.

THE GUARD BY CONDITION -- A READING, NOT A SKIP
-----------------------------------------------
* no ``U+0020`` in the cmap -> ``no_space``: no value, face named;
* a ``space`` glyph that carries contours -> ``inked_space``: no value, named;
* a space advance of 0 -> ``zero_advance``: the value **0.0**, named;
* no GPOS ``kern`` feature and no ``kern`` table at all -> ``no_kerning``: the
  value **0.0**, named.  A face that kerns nothing is evidence about how large
  a kern a text face needs, which is the quantity the row states;
* a kern table whose pairs are none of this corpus's -> ``no_repertoire_pairs``:
  the value **0.0**, named;
* a kern feature this reader CANNOT ENUMERATE -> a **FAILURE**, named in
  ``failures``, no value, ``n`` falls.  A reader that silently returned 0 for
  what it could not parse would write the population's kern cap down to
  nothing and nobody could see it.

    python tools/measure_font_tables.py --verify   # the per-role table
    python tools/measure_font_tables.py --check    # reproduction guard
    python tools/measure_font_tables.py            # -> font-tables.json

The rows reach ``verdicts.json`` through ``tools/regenerate_evidence.py``.
"""
from __future__ import annotations

import json
import os
from typing import Dict, List, Optional, Sequence, Set, Tuple

import numpy as np

import probe as probe_base                                     # noqa: E402
import analyze_wide                                            # noqa: E402
import replication                                             # noqa: E402
from measure_refs import load_font                             # noqa: E402

ROOT, WIDE, REFDATA = probe_base.ROOT, probe_base.WIDE, probe_base.REFDATA
bound_population = probe_base.bound_population

#: The batch stamp every row this tool lands carries.
BATCH = "font-tables"

SPACE_CP = 0x20

#: The rows this batch LANDS, in the order the report prints them.
LANDED: Tuple[str, ...] = ("space_advance_over_em", "kern_max_over_em")

#: Recorded as an aggregate and NOT landed: the same kern maximum over the
#: faces that state at least one repertoire pair, so the cost of the
#: zero-readings is visible without the landed row having a second row to
#: choose between.
NOT_LANDED: Dict[str, str] = {
    "kern_max_over_em_kerning_faces":
        "the same maximum over only the faces that state at least one kern "
        "pair of this corpus's repertoire.  Recorded so the cost of the "
        "zero-readings is visible; NOT a row, because the population's own "
        "answer to 'how large a kern does a text face need' includes the "
        "faces that answer 'none'",
}

#: What each landed row settles, for the artifact's own record.
SETTLES: Dict[str, str] = {
    "space_advance_over_em":
        "genome spacing.word_space -- the dial with no row of any kind",
    "kern_max_over_em":
        "genome kerning.max -- the dial with no row for a kern maximum",
}

DOMAINS: Dict[str, Dict[str, object]] = {
    "space_advance_over_em": {
        "axis": "h",
        "cross_subject": False,
        "domain": "length",
        "reference": "em",
        "space": "ink",
        "subject": "space",
        "note": ("the word space's own advance width over the em, read from "
                 "`hmtx` for the glyph the best cmap maps U+0020 to.  The "
                 "`space: ink` type is the family's (every *_advance_over_em "
                 "row carries it) and means the reading is a table fact about "
                 "the rendered glyph, not a centreline recovery; the space "
                 "glyph itself carries no ink, which is what makes an advance "
                 "the only thing there is to read.  Consumed by "
                 "phene_type.build.otf.word_space_advance as word_space x upm"),
    },
    "kern_max_over_em": {
        "axis": "h",
        "cross_subject": True,
        "domain": "length",
        "reference": "em",
        "space": "ink",
        "subject": "pair",
        "note": ("the largest kern a face states for any ordered pair of this "
                 "corpus's own repertoire, as abs(XAdvance) over the em, from "
                 "GPOS's `kern` feature (PairPos formats 1 and 2, through "
                 "Extension) unioned with the legacy `kern` table.  "
                 "cross_subject because a kern is a fact about a PAIR and "
                 "about no single glyph.  A face that states no kern at all "
                 "reads 0.0, which is a reading and not a skip.  Consumed by "
                 "phene_type.spacing.kerning.KerningPolicy.cap as max x upm"),
    },
}


# ==========================================================================
# the repertoire
# ==========================================================================

def corpus_repertoire() -> Set[int]:
    """Every codepoint THIS CORPUS draws, read from the loader.

    The pair guard's whole definition.  Read rather than restated so that a
    letter joining or leaving the corpus moves the guard with no edit here.
    """
    from phene_type.schema import loader

    corpus = loader.load_corpus()
    out: Set[int] = set()
    for letter in corpus.characters.values():
        cp = getattr(letter, "codepoint", None)
        if cp:
            out.add(int(cp))
    return out


class UnreadableKerning(Exception):
    """A face states kerning this reader cannot enumerate.  Never a zero."""


# ==========================================================================
# the tables
# ==========================================================================

def _space_reading(font, upem: float) -> Tuple[Optional[float], str]:
    """``(value, condition)`` for ``space_advance_over_em``."""
    cmap = font.getBestCmap()
    name = cmap.get(SPACE_CP)
    if name is None:
        return None, "no_space"
    glyph_set = font.getGlyphSet()
    if name not in glyph_set:
        return None, "no_space"
    try:
        from fontTools.pens.boundsPen import BoundsPen

        pen = BoundsPen(glyph_set)
        glyph_set[name].draw(pen)
        if pen.bounds is not None:
            return None, "inked_space"
    except Exception:                                          # noqa: BLE001
        # A space glyph whose outline cannot be drawn is still a space: the
        # advance is in `hmtx` either way and that is what is read.
        pass
    advance = float(font["hmtx"][name][0])
    if advance == 0.0:
        return 0.0, "zero_advance"
    return advance / upem, "read"


def _kern_feature_lookups(font) -> Tuple[List[int], bool]:
    """``(lookup indices the `kern` feature reaches, feature present)``."""
    if "GPOS" not in font:
        return [], False
    table = font["GPOS"].table
    flist = getattr(table, "FeatureList", None)
    if flist is None:
        return [], False
    indices: List[int] = []
    present = False
    for record in flist.FeatureRecord:
        if record.FeatureTag != "kern":
            continue
        present = True
        indices.extend(record.Feature.LookupListIndex or [])
    return sorted(set(indices)), present


def _pairpos_values(sub, glyph_order: Sequence[str],
                    keep: Set[str]) -> Dict[Tuple[str, str], int]:
    """Every ``(left, right) -> XAdvance`` one ``PairPos`` subtable states."""
    out: Dict[Tuple[str, str], int] = {}
    fmt = getattr(sub, "Format", None)
    if fmt == 1:
        coverage = sub.Coverage.glyphs
        for left, pairset in zip(coverage, sub.PairSet):
            if left not in keep:
                continue
            for record in pairset.PairValueRecord:
                right = record.SecondGlyph
                if right not in keep:
                    continue
                value = getattr(record.Value1, "XAdvance", 0) or 0
                if value:
                    out[(left, right)] = int(value)
        return out
    if fmt == 2:
        coverage = set(sub.Coverage.glyphs)
        cd1 = getattr(sub, "ClassDef1", None)
        cd2 = getattr(sub, "ClassDef2", None)
        classes1 = dict(getattr(cd1, "classDefs", {}) or {})
        classes2 = dict(getattr(cd2, "classDefs", {}) or {})
        # class 0 is "everything in coverage / in the font not otherwise
        # classed", which is the only reason the glyph order is needed here.
        left_by_class: Dict[int, List[str]] = {}
        for glyph in coverage:
            if glyph not in keep:
                continue
            left_by_class.setdefault(classes1.get(glyph, 0), []).append(glyph)
        right_by_class: Dict[int, List[str]] = {}
        for glyph in glyph_order:
            if glyph not in keep:
                continue
            right_by_class.setdefault(classes2.get(glyph, 0), []).append(glyph)
        for i, record1 in enumerate(sub.Class1Record):
            lefts = left_by_class.get(i)
            if not lefts:
                continue
            for j, record2 in enumerate(record1.Class2Record):
                rights = right_by_class.get(j)
                if not rights:
                    continue
                value = getattr(record2.Value1, "XAdvance", 0) or 0
                if not value:
                    continue
                for left in lefts:
                    for right in rights:
                        out[(left, right)] = int(value)
        return out
    raise UnreadableKerning(f"PairPos format {fmt!r}")


def _gpos_pairs(font, keep: Set[str]) -> Tuple[Dict[Tuple[str, str], int], bool]:
    """``(pairs, the `kern` feature is present)``, from GPOS."""
    indices, present = _kern_feature_lookups(font)
    if not present:
        return {}, False
    lookups = font["GPOS"].table.LookupList.Lookup
    glyph_order = font.getGlyphOrder()
    out: Dict[Tuple[str, str], int] = {}
    for index in indices:
        try:
            lookup = lookups[index]
        except (IndexError, TypeError) as exc:                 # noqa: PERF203
            raise UnreadableKerning(f"lookup {index}: {exc}") from exc
        subtables = list(lookup.SubTable or [])
        kind = lookup.LookupType
        if kind == 9:                                   # Extension Positioning
            resolved = []
            for sub in subtables:
                inner = getattr(sub, "ExtSubTable", None)
                if inner is None:
                    raise UnreadableKerning("Extension with no ExtSubTable")
                resolved.append((sub.ExtensionLookupType, inner))
            subtables = resolved
        else:
            subtables = [(kind, sub) for sub in subtables]
        for sub_kind, sub in subtables:
            if sub_kind != 2:
                # A `kern` feature may legitimately reach a single-adjustment
                # or contextual lookup; those state no pair kern and are not
                # an unreadable table.
                continue
            out.update(_pairpos_values(sub, glyph_order, keep))
    return out, True


def _legacy_pairs(font, keep: Set[str]) -> Tuple[Dict[Tuple[str, str], int], bool]:
    """``(pairs, a `kern` table is present)``, from the legacy table."""
    if "kern" not in font:
        return {}, False
    out: Dict[Tuple[str, str], int] = {}
    for subtable in font["kern"].kernTables:
        table = getattr(subtable, "kernTable", None)
        if table is None:
            raise UnreadableKerning("kern subtable with no kernTable")
        for (left, right), value in table.items():
            if left in keep and right in keep and value:
                out[(left, right)] = int(value)
    return out, True


def _kern_reading(font, upem: float, repertoire: Set[int]
                  ) -> Tuple[Optional[float], str, int]:
    """``(value, condition, pairs counted)`` for ``kern_max_over_em``."""
    cmap = font.getBestCmap()
    keep = {name for cp, name in cmap.items() if cp in repertoire}
    gpos, gpos_present = _gpos_pairs(font, keep)
    legacy, legacy_present = _legacy_pairs(font, keep)
    # A shaper that reads GPOS ignores `kern`, so GPOS wins on a pair both
    # state; the two are UNIONED, never summed.
    pairs = dict(legacy)
    pairs.update(gpos)
    if not gpos_present and not legacy_present:
        return 0.0, "no_kerning", 0
    if not pairs:
        return 0.0, "no_repertoire_pairs", 0
    return max(abs(v) for v in pairs.values()) / upem, "read", len(pairs)


def measure_face(path: str, family: Optional[str],
                 repertoire: Set[int]) -> Tuple[Dict[str, float],
                                                Dict[str, str], int]:
    """``(measures, conditions, kern pairs)`` for one face."""
    font, _index = load_font(str(path), family, "Regular")
    try:
        upem = float(font["head"].unitsPerEm)
        measures: Dict[str, float] = {}
        conditions: Dict[str, str] = {}
        value, condition = _space_reading(font, upem)
        conditions["space_advance_over_em"] = condition
        if value is not None:
            measures["space_advance_over_em"] = float(value)
        value, condition, n_pairs = _kern_reading(font, upem, repertoire)
        conditions["kern_max_over_em"] = condition
        if value is not None:
            measures["kern_max_over_em"] = float(value)
        return measures, conditions, n_pairs
    finally:
        font.close()


# ==========================================================================
# the official run
# ==========================================================================

# ==========================================================================
# the reproduction guard
# ==========================================================================

def _aggregates(rows: Sequence[Dict]) -> Dict[str, Dict[str, float]]:
    out: Dict[str, Dict[str, float]] = {}
    for row in rows:
        cell = {"mean": round(float(row["mean"]), 6),
                "sd": round(float(row["sd"]), 6),
                "n": int(row["n"]), "verdict": row["verdict"]}
        for klass in analyze_wide.CLASSES:
            entry = row["classes"].get(klass)
            if entry and entry.get("n"):
                cell[klass] = round(float(entry["mean"]), 6)
        out[row["measure"]] = cell
    return out


def _published() -> Dict[str, Dict[str, float]]:
    """The published aggregates, from the tracked evidence artifact."""
    path = os.path.join(WIDE, "verdicts.json")
    rows = [r for r in json.load(open(path)) if r["measure"] in LANDED]
    return _aggregates(rows)


def check() -> int:
    """Re-measure and assert the published aggregates come back."""
    want = _published()
    if not want:
        print("no published row of this batch in refdata/wide/verdicts.json; "
              "run tools/regenerate_evidence.py first")
        return 1
    got = _aggregates(official_run()["rows"])          # type: ignore[arg-type]
    bad = 0
    for measure in sorted(want):
        if measure not in got:
            print(f"  MISSING {measure}")
            bad += 1
            continue
        for key, value in sorted(want[measure].items()):
            mine = got[measure].get(key)
            if isinstance(value, float):
                ok = mine is not None and abs(float(mine) - value) < 5e-6
            else:
                ok = mine == value
            if not ok:
                print(f"  DIFFERS {measure}.{key}: published {value!r}, "
                      f"re-measured {mine!r}")
                bad += 1
    print(f"\nfont-tables --check: {len(want)} row(s), {bad} difference(s)")
    return 1 if bad else 0


def _verify() -> int:
    """The per-ROLE replication table (BOUNDARIES §2 rule 6)."""
    repertoire = corpus_repertoire()
    roles = replication.roles()
    if not roles:
        print("no replication set on disk (refdata/wide/ not fetched?)")
        return 1
    print(f"{'role':14s} {'class':16s} "
          + " ".join(f"{m:26s}" for m in LANDED))
    for role, path, klass, family in roles:
        row, cond, n_pairs = measure_face(path, family, repertoire)
        cells = []
        for measure in LANDED:
            value = row.get(measure)
            cells.append(f"{value:+.4f} ({cond[measure]:<18s})"
                         if value is not None
                         else f"{'--':>7s} ({cond[measure]:<18s})")
        print(f"{role:14s} {klass:16s} " + " ".join(cells)
              + f"  pairs={n_pairs}")
    return 0


class FontTables(probe_base.Probe):
    """The two dials a face states in its own TABLES rather than in its ink."""

    module = "measure_font_tables"
    batch = BATCH
    out = "font-tables.json"
    landed = LANDED
    keep = "finite"
    order = "landed"
    no_face_names = True
    sort_keys = False
    domains = DOMAINS
    population_note = probe_base.LEDGER_NOTE
    round_note = "the no-row-dials batch, font tables"

    def official_run(self, **kw):
        repertoire = corpus_repertoire()
        print(f"measuring the bound population against {len(repertoire)} "
              f"corpus codepoint(s) ...")
        measures: Dict[str, Dict[str, float]] = {}
        conditions: Dict[str, Dict[str, str]] = {}
        failures: Dict[str, List[str]] = {}
        pair_counts: Dict[str, int] = {}
        census: Dict[str, int] = {
            "faces": 0, "no_space": 0, "inked_space": 0, "zero_advance": 0,
            "no_kerning": 0, "no_repertoire_pairs": 0, "kerning_faces": 0,
        }
        for label, _klass, path, family in self.population():
            try:
                row, cond, n_pairs = measure_face(path, family, repertoire)
            except UnreadableKerning as exc:
                print(f"  !! {label}: unreadable kerning: {exc}")
                failures[label] = [f"UnreadableKerning: {exc}"]
                continue
            except Exception as exc:                          # noqa: BLE001
                print(f"  !! {label}: {type(exc).__name__}: {exc}")
                failures[label] = [f"{type(exc).__name__}: {exc}"]
                continue
            measures[label] = row
            conditions[label] = cond
            pair_counts[label] = n_pairs
            census["faces"] += 1
            for key in ("no_space", "inked_space", "zero_advance"):
                if cond["space_advance_over_em"] == key:
                    census[key] += 1
            for key in ("no_kerning", "no_repertoire_pairs"):
                if cond["kern_max_over_em"] == key:
                    census[key] += 1
            if cond["kern_max_over_em"] == "read":
                census["kerning_faces"] += 1
        print("  " + ", ".join(f"{k} {v}" for k, v in census.items()))

        rows, _pop = self.analyse(measures)
        rows = self.stamp(rows)
        for row in rows:
            row["settles"] = SETTLES[row["measure"]]
        self.report_missing(rows)
        for row in rows:
            print(f"  {row['measure']:34s} {row['verdict']:10s} "
                  f"n={row['n']:2d} mean={row['mean']:+8.4f} "
                  f"sd={row['sd']:7.4f} range={row['range']:7.4f} "
                  f"tol={row['tol']}")
            for klass in analyze_wide.CLASSES:
                cell = row["classes"].get(klass) or {}
                if cell.get("n"):
                    print(f"      {klass:16s} n={cell['n']:2d} "
                          f"mean={cell['mean']:+.4f} "
                          f"sd={(cell['sd'] or 0.0):.4f}")

        # the measured-but-not-landed aggregate, for the record
        kerning_only = [row["kern_max_over_em"]
                        for label, row in measures.items()
                        if conditions[label]["kern_max_over_em"] == "read"]
        entry: Dict[str, object] = {
            "reason": NOT_LANDED["kern_max_over_em_kerning_faces"],
            "n": len(kerning_only)}
        if kerning_only:
            entry.update({"mean": float(np.mean(kerning_only)),
                          "sd": (float(np.std(kerning_only, ddof=1))
                                 if len(kerning_only) > 1 else 0.0),
                          "min": float(min(kerning_only)),
                          "max": float(max(kerning_only))})
        print(f"  {'kern_max_over_em_kerning_faces':34s} NOT LANDED "
              f"n={entry['n']}"
              + (f" mean={entry['mean']:+.4f} sd={entry['sd']:.4f}"
                 if kerning_only else ""))

        return self.header(
            pre_registered={
                "repertoire_codepoints": sorted(repertoire),
                "space_codepoint": SPACE_CP,
                "kern_value": "Value1.XAdvance, abs, over unitsPerEm",
                "sources": ["GPOS/kern (PairPos 1 and 2, through Extension)",
                            "the legacy kern table (format 0)"]},
            settles=dict(SETTLES),
            not_landed={"kern_max_over_em_kerning_faces": entry},
            census=census, conditions=conditions, kern_pairs=pair_counts,
            failures=failures, fonts=measures, rows=rows,
            domains={m: DOMAINS[m] for m in LANDED})

    check = staticmethod(check)

    def arguments(self, ap):
        ap.add_argument("--verify", action="store_true",
                        help="the per-role replication table")

    def dispatch(self, args):
        return _verify() if args.verify else None


PROBE = FontTables()
#: this module's own docstring is its method statement
PROBE.method = __doc__
probe_base.expose(PROBE, globals())

if __name__ == "__main__":
    raise SystemExit(PROBE.main())
