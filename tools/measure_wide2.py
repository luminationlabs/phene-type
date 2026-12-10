#!/usr/bin/env python3
"""Re-measure the full property set over the widened (wide2) population.

This is the wide pipeline (`tools/measure_wide.py` + `tools/analyze_wide.py`
+ `tools/measure_settling.py`) run again over the widened corpus, writing to
*new* files so nothing the evidence checker depends on moves:

    refdata/wide/metrics-wide2.json    every base property, every face
    refdata/wide/settling-wide2.json   every settling property, every face
    refdata/wide/verdicts-wide2.json   the verdict rows over the wide2 population
    refdata/wide/verdict-flips.json    every row whose verdict changed vs verdicts-46.json,
                                       when a local verdicts-46.json is present

All four are untracked local outputs (2026-12-09): the bound artifact,
``verdicts.json``, carries the same rows, and is what every tracked
derivation reads.

The probe code is imported unchanged, so a face of the earlier population
measured here must reproduce its published value exactly; `--check` asserts
that and is the guard against "the corpus grew and so did the code".

Population policy
-----------------
Faces flagged ``display`` or ``condensed`` are measured but excluded from the
default population, exactly as a drop-in face that duplicates a fetched one
already is (``measure_wide.DUPLICATES``, worked out from the manifest).
``--with-flagged`` includes them, which is how the stability check in
docs/research/STYLE-SPACE.md asks whether a verdict survives the display faces.
"""
from __future__ import annotations

import argparse
import json
import os
import traceback

import probe                        # noqa: E402  (the path bootstrap)
import measure_wide as mw          # noqa: E402
import measure_settling as msx     # noqa: E402
import analyze_wide                # noqa: E402

ROOT, WIDE, REFDATA = probe.ROOT, probe.WIDE, probe.REFDATA

#: measure_wide2 is the ESCAPE HATCH of the registry: it has no
#: ``Probe`` because it does not sweep the population glyph by glyph -- it
#: merges two whole per-face measurement passes (``measure_wide``'s and
#: ``measure_settling``'s) that each carry their own gitignored cache, and
#: ``measure_settling.classify`` does the analysis ``Probe.analyse`` would
#: otherwise do.  ``tools/probe.py``'s registry calls the module-level
#: ``official_run`` below, which is the contract a probe on the hatch keeps.


def load_faces():
    """The manifest's tag table, from ``refdata/wide/faces.json``.

    That file is a GENERATED, gitignored cache of ``refdata/fonts.yaml``'s
    own columns (``.gitignore``'s rule-1 note), written by
    ``tools/fetch_fonts.py`` after a fetch.  A tree whose fonts arrived any
    other way -- a copy, a restore, a CI cache step -- has the fonts and not
    the index, and every probe that reads this raised ``FileNotFoundError``
    on it.  So it is **built on demand** from the manifest, which is the
    tracked file it is a cache of, rather than required.
    """
    path = os.path.join(WIDE, "faces.json")
    if not os.path.exists(path):
        from phene_type.model.population import write_face_index
        write_face_index(REFDATA)
        print(f"  (generated {os.path.relpath(path, os.path.dirname(WIDE))} "
              f"from the manifest -- it is a gitignored cache)", flush=True)
    return json.load(open(path))


def load_corpus2():
    """(label, klass, path, ttc family) for every face in the wide2 corpus.

    Every fetched face the manifest lists (``mw.fetched_faces``), then the
    drop-in faces.
    """
    from phene_type.model.population import face_files

    files = face_files(mw.REFDATA)
    out = []
    for key, klass in mw.fetched_faces():
        p = str(files[key][0])
        if os.path.exists(p):
            out.append((key, klass, p, None))
        else:
            print(f"  !! missing the file for {key}")
    # The drop-in faces, under the manifest's own labels (mw.KNOWN is the
    # loader; the manifest decides who is in it and what each is called).
    for label, fname, family in mw.KNOWN:
        p = os.path.join(REFDATA, fname)
        if os.path.exists(p):
            out.append((label, "grotesque", p, family))
    return out


def _tag(res: dict, tags: dict) -> dict:
    """Stamp one face's manifest tags onto its measured profile.

    The TWO AXES (`serif` / `style`) come from the
    manifest through `faces.json` and from nowhere else, so the taxonomy the
    statistics are computed over is the manifest's and a stale cache cannot
    carry another one.  `substyle` rides with them, descriptive only.
    """
    res["serif"] = bool(tags.get("serif", False))
    res["style"] = str(tags.get("style", "?"))
    res["substyle"] = str(tags.get("substyle", "?"))
    res.pop("subclass", None)
    # a readable label for the logs and the per-face failure report; DERIVED,
    # and no statistic reads it (`analyze_wide.class_of` reads the axes).
    res["class"] = analyze_wide.class_of(res)
    res.setdefault("source", tags.get("source", "?"))
    res.setdefault("face_flags", tags.get("flags", []))
    return res


def measure_all(kind: str, cache: str | None):
    """kind: 'base' | 'settling'.  Reuse `cache` for faces already in it."""
    faces = load_faces()
    prev = {}
    if cache and os.path.exists(cache):
        try:
            prev = json.load(open(cache))["fonts"]
        except Exception:
            prev = {}
    corpus = load_corpus2()
    print(f"{kind}: {len(corpus)} faces "
          f"({len(prev)} reusable from cache)", flush=True)
    results = {}
    for label, klass, path, family in corpus:
        if label in prev and prev[label].get("measures"):
            results[label] = prev[label]
            continue
        try:
            if kind == "base":
                res = mw.WideProfile(path, label, klass, family).measure()
            else:
                res = msx.SettlingProfile(path, label, klass,
                                          family).measure_settling()
        except Exception as exc:
            print(f"  FAIL {label}: {exc}")
            traceback.print_exc()
            results[label] = {"label": label, "class": klass,
                              "fatal": f"{type(exc).__name__}: {exc}",
                              "measures": {}, "failures": [], "census": {}}
            continue
        res["narrow_ref"] = label in mw.NARROW_REFS
        if label in mw.DUPLICATES:
            res["duplicate_of"] = mw.DUPLICATES[label]
        results[label] = _tag(res, faces.get(label, {}))
        nf = len(res["failures"])
        print(f"  {label:24s} {klass:10s} {len(res['measures']):3d} measures"
              + (f", {nf} probe failures: {res['failures']}" if nf else ""),
              flush=True)
    # tags for the reused rows too -- and the two AXES are re-stamped, not
    # defaulted, so an older cache cannot leave a face without the pair
    # `analyze_wide.class_of` reads.
    for label, res in results.items():
        _tag(res, faces.get(label, {}))
    return results


def population(fonts: dict, with_flagged: bool) -> dict:
    out = {}
    for k, v in fonts.items():
        if v.get("duplicate_of") or v.get("fatal"):
            continue
        if not with_flagged and v.get("face_flags"):
            continue
        out[k] = v
    return out


def _write_sidecars_if_absent(base_fonts: dict, sett_fonts: dict) -> list:
    """Write ``metrics-wide2.json`` / ``settling-wide2.json`` if they are not there.

    The two per-face sidecars are gitignored (BOUNDARIES §3).  If only
    ``main()`` wrote them, ``official_run`` would read them when they existed
    and re-measure all 78 faces when they did not, for ever.  On a clean clone
    that costs two things: the base pipeline re-measures on every run, and
    **`tools/style_space.py` cannot run at all**, because it reads these two
    files directly and nothing else writes them.

    So they are written when absent -- the cache built rather than required --
    and never overwritten when present, so a developer's tree, where ``main()``
    wrote them with its own reproduction check inside, is untouched.
    The blob is ``main()``'s minus that check, which needs ``metrics.json``
    and ``settling.json``: the earlier population's sidecars, also gitignored,
    also absent on a clone, and read by nothing here.
    """
    written = []
    meta = {
        "generated_by": "tools/measure_wide2.py (official_run)",
        "corpus": "wide2",
        "faces": load_faces(),
        "population_policy": (
            "faces flagged display or condensed are measured but excluded "
            "from the population statistics; so is any drop-in face the "
            "manifest shows to be the same family as a fetched one ("
            + ", ".join(f"{k} duplicates {v}"
                        for k, v in sorted(mw.DUPLICATES.items()))
            + ")"),
        "reproduction_drift": None,
        "note": ("CACHE, NOT AN AUTHORITY.  Written by official_run because "
                 "this tree had none; `python tools/measure_wide2.py` writes "
                 "the fuller blob, with the batch-1 reproduction check."),
    }
    for name, extra, fonts in (
            ("metrics-wide2.json", {"method": mw.METHOD}, base_fonts),
            ("settling-wide2.json",
             {"method": msx.METHOD_SETTLING, "batch": "0b"}, sett_fonts)):
        path = os.path.join(WIDE, name)
        if os.path.exists(path):
            continue
        with open(path, "w") as fh:
            json.dump({**meta, **extra, "fonts": fonts}, fh,
                      indent=1, sort_keys=True)
        written.append(name)
    if written:
        print(f"  (wrote the gitignored per-face sidecar(s) this tree lacked: "
              f"{', '.join(written)})", flush=True)
    return written


def official_run(remeasure: bool = False,
                 with_flagged: bool = False) -> dict:
    """The base rows of the bound artifact, in the shape a probe returns.

    ``tools/regenerate_evidence.py`` asks this module for its rows the same
    way it asks every other probe.  The body is exactly what ``main`` runs to write
    ``verdicts-wide2.json``: measure the base properties and the settling
    properties over the manifest's population, merge, and put both through
    ``analyze_wide.analyse``'s verdict bar via ``measure_settling.classify``.

    The rows ``classify`` calls *existing* carry NO ``batch`` field -- they are
    the base wide pipeline's, and the artifact has never stamped them; the ones
    it calls *new* carry ``batch: "0b"``.  Both halves are this module's, which
    is why one entry in the runner's order table covers them.

    ``remeasure`` ignores ``metrics-wide2.json`` / ``settling-wide2.json``,
    the gitignored per-face caches, and re-runs every probe over every face.
    """
    base_cache = None if remeasure else os.path.join(WIDE,
                                                     "metrics-wide2.json")
    sett_cache = None if remeasure else os.path.join(WIDE,
                                                     "settling-wide2.json")
    base_fonts = measure_all("base", base_cache)
    sett_fonts = measure_all("settling", sett_cache)
    _write_sidecars_if_absent(base_fonts, sett_fonts)

    pop_base = {"fonts": population(base_fonts, with_flagged)}
    pop_sett = {k: v for k, v in sett_fonts.items() if k in pop_base["fonts"]}
    existing, new_rows, pop = msx.classify(pop_base, pop_sett)
    rows = existing + new_rows
    rows.sort(key=lambda r: r["measure"])
    for r in rows:
        r["corpus"] = "wide2"
    counts = {v: sum(1 for r in rows if r["verdict"] == v)
              for v in ("INVARIANT", "BANDED", "FREE")}
    print(f"  {len(pop)} faces, {len(rows)} rows {counts} "
          f"({len(existing)} unstamped + {len(new_rows)} batch 0b)")
    return {
        "generated_by": "tools/measure_wide2.py",
        "corpus": "wide2",
        "rows": rows,
        "domains": msx.build_domains([r["measure"] for r in rows]),
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--remeasure", action="store_true",
                    help="ignore the caches and re-run every probe")
    ap.add_argument("--check", action="store_true",
                    help="assert the earlier faces reproduce metrics.json")
    ap.add_argument("--with-flagged", action="store_true",
                    help="keep display/condensed faces in the population")
    args = ap.parse_args(argv)

    base_cache = None if args.remeasure else os.path.join(WIDE, "metrics-wide2.json")
    sett_cache = None if args.remeasure else os.path.join(WIDE, "settling-wide2.json")

    base_fonts = measure_all("base", base_cache)
    sett_fonts = measure_all("settling", sett_cache)

    # ---- reproduction check against the published numbers ----------------
    pub = json.load(open(os.path.join(WIDE, "metrics.json")))["fonts"]
    pub_s = json.load(open(os.path.join(WIDE, "settling.json")))["fonts"]
    drift = []
    for src, new in ((pub, base_fonts), (pub_s, sett_fonts)):
        for label, old in src.items():
            if label not in new:
                continue
            for m, v in old.get("measures", {}).items():
                w = new[label].get("measures", {}).get(m)
                if v is None or w is None:
                    if v != w:
                        drift.append((label, m, v, w))
                    continue
                if abs(v - w) > 1e-9:
                    drift.append((label, m, v, w))
    print(f"\nreproduction: {len(drift)} previously published values moved")
    for d in drift[:10]:
        print(f"  {d[0]} {d[1]}: {d[2]} -> {d[3]}")
    if args.check:
        return 0 if not drift else 1

    faces = load_faces()
    meta = {
        "generated_by": "tools/measure_wide2.py",
        "corpus": "wide2",
        "faces": faces,
        "population_policy": (
            "faces flagged display or condensed are measured but excluded "
            "from the population statistics; so is any drop-in face the "
            "manifest shows to be the same family as a fetched one ("
            + ", ".join(f"{k} duplicates {v}"
                        for k, v in sorted(mw.DUPLICATES.items()))
            + ")"),
        "reproduction_drift": drift,
    }
    json.dump({**meta, "method": mw.METHOD, "fonts": base_fonts},
              open(os.path.join(WIDE, "metrics-wide2.json"), "w"),
              indent=1, sort_keys=True)
    json.dump({**meta, "method": msx.METHOD_SETTLING, "batch": "0b",
               "fonts": sett_fonts},
              open(os.path.join(WIDE, "settling-wide2.json"), "w"),
              indent=1, sort_keys=True)

    # ---- verdicts over the wide2 population ------------------------------
    pop_base = {"fonts": population(base_fonts, args.with_flagged)}
    pop_sett = {k: v for k, v in sett_fonts.items() if k in pop_base["fonts"]}
    existing, new_rows, pop = msx.classify(pop_base, pop_sett)
    rows = existing + new_rows
    rows.sort(key=lambda r: r["measure"])
    for r in rows:
        r["corpus"] = "wide2"
    json.dump(rows, open(os.path.join(WIDE, "verdicts-wide2.json"), "w"),
              indent=1)

    # ---- flips -----------------------------------------------------------
    p_old = os.path.join(WIDE, "verdicts-46.json")
    if not os.path.exists(p_old):
        print(f"\nwide2 population: {len(pop)} faces, {len(rows)} rows "
              "(no local verdicts-46.json, so no verdict-flips.json)")
        return 0
    old_rows = {r["measure"]: r for r in json.load(open(p_old))}
    new_by = {r["measure"]: r for r in rows}
    flips, gone, added = [], [], []
    for m, r in new_by.items():
        o = old_rows.get(m)
        if o is None:
            added.append(m)
            continue
        if o["verdict"] != r["verdict"]:
            flips.append({
                "measure": m, "old": o["verdict"], "new": r["verdict"],
                "old_n": o["n"], "new_n": r["n"],
                "old_range": o["range"], "new_range": r["range"],
                "old_cv": o["cv"], "new_cv": r["cv"],
                "old_eta2": o["eta2"], "new_eta2": r["eta2"],
                "tol": r["tol"], "unit": r["unit"],
                "new_min": r["min"], "new_max": r["max"],
                "new_mean": r["mean"],
                "argmin": r["argmin"], "argmax": r["argmax"],
                "old_flags": o["flags"], "new_flags": r["flags"],
            })
    for m in old_rows:
        if m not in new_by:
            gone.append(m)
    order = {"INVARIANT": 0, "BANDED": 1, "FREE": 2}
    flips.sort(key=lambda f: (order[f["old"]], order[f["new"]], f["measure"]))
    counts_old = {v: sum(1 for r in old_rows.values() if r["verdict"] == v)
                  for v in ("INVARIANT", "BANDED", "FREE")}
    counts_new = {v: sum(1 for r in rows if r["verdict"] == v)
                  for v in ("INVARIANT", "BANDED", "FREE")}
    json.dump({
        "doc": ("verdict changes between refdata/wide/verdicts-46.json (46-face "
                "batch-1 population) and refdata/wide/verdicts-wide2.json "
                f"({len(pop)}-face wide2 text-face population)"),
        "population_wide1": 46,
        "population_wide2": len(pop),
        "counts_wide1": counts_old, "counts_wide2": counts_new,
        "n_flips": len(flips), "flips": flips,
        "rows_only_in_wide1": gone, "rows_only_in_wide2": added,
    }, open(os.path.join(WIDE, "verdict-flips.json"), "w"), indent=1)

    print(f"\nwide2 population: {len(pop)} faces, {len(rows)} rows "
          f"{counts_new}  (was 46 faces {counts_old})")
    print(f"verdict flips: {len(flips)}")
    for f in flips[:40]:
        print(f"  {f['old']:9s} -> {f['new']:9s}  {f['measure']}")
    if gone:
        print(f"rows that dropped out: {gone}")
    if added:
        print(f"rows that appeared: {added}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
