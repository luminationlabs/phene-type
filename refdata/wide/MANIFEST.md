# `refdata/wide/` — what is here, and how to regenerate it

This is the readable provenance record for the wide reference corpus: what every file in this directory is, which tool writes it, and the command that rebuilds it. It is the companion to the machine-read manifest.

**No face is named here.** [`refdata/fonts.yaml`](../fonts.yaml) is the single source of truth for population membership and the one tracked file that names a face: one entry per face with its family, subfamily, weight, version, licence, source URL, SHA-256, the path it belongs at, its axis tags, its role, and what its absence would affect. Everything else in the tree refers to a face through a ROLE resolved at run time (`phene_type.evaluate.subsets`), which is what `tests/test_face_names.py` gates.

## The corpus

**No font binary is tracked** (`.gitignore`, BOUNDARIES §3). Two commands put the corpus on disk:

```
python tools/fetch_fonts.py     # the open faces, checksum-verified
                                # the drop-in faces are copied in by hand —
                                # refdata/fonts.yaml's `obtain:` says from where
phene-type fonts check          # what is present, what is missing, and what
                                # each absence would break
```

Every face is a **Regular** (weight 400, upright). A family that ships only a variable font was instantiated to a static instance with `fontTools.varLib.instancer` at `wght=400` (and `opsz=14` where an optical-size axis exists), all other axes pinned to their default; the manifest's `instance` field records the location.

**Two digests, and why.** The manifest carries the digest of the file as downloaded and a second digest of the file on disk. They differ for an instanced face, and the on-disk one is *not* reproducible by re-running the fetch: `fontTools` stamps `head.modified` with the moment of instancing. The manifest therefore also carries a digest computed with that field zeroed, and that one does reproduce for every instanced face — it is the digest a verification should use.

The bound population is the **72 text faces**: every fetched face minus those the manifest flags `display` or `condensed`. Each face carries two independent axis tags plus two descriptive ones:

| tag | values | meaning |
| --- | --- | --- |
| `serif` | true / false | **the serif axis**: does the face have serifs. Its two answers are spelled `serif` and `sans` wherever a class key spells them |
| `style` | grotesque / humanist / geometric (sans); old-style / transitional / slab / didone (serif) | **the style axis**: the trade's style word. A condensed grotesque is still `grotesque`; a slab is `slab` and not "serif", which is the distinction a single crossed enum cannot carry |
| `substyle` | neo-grotesque, gothic, humanist, geometric, old-style, transitional, slab, didone, legibility | the finer historical bucket, **descriptive only** — no verdict, class table or envelope reads it |
| `source` | google-mainstream / foundry-native / independent | where the file came from: the `google/fonts` monorepo, the foundry's own repository, or outside the GF library entirely |
| `flags` | display, condensed | measured and stored, excluded from the default text-face population |

The four bound **classes** the analysis groups by — `sans/grotesque`, `sans/humanist`, `sans/geometric`, `serif` — are derived from the two axes and stored in no file: slabs, didones and old-styles all fall in `serif`.

Licences are per-face in the manifest. All are permissive (OFL 1.1, Apache 2.0, MIT, the GUST Font License, the Bitstream Vera licence); each file's upstream licence text lives beside it at its Origin link. **No copyleft-licensed font binary is stored or fetched here**, and the drop-in faces are local-measurement only and never redistributed (`refdata/LICENSE-NOTES.md`).

## Tracked artifacts

Aggregates and provenance only — never per-font-per-feature values (BOUNDARIES §3).

| File | Written by | What it is |
| --- | --- | --- |
| `verdicts.json` | `tools/regenerate_evidence.py` | **the BOUND artifact**: one row per measure over the 72-face text-face population — population statistics, per-class statistics, the INVARIANT / BANDED / FREE verdict, flags and the extreme faces. This is what `phene_type.schema.evidence_check.default_verdicts_path()` loads, i.e. the population every `invariant()` / `norm()` / `free()` citation and every envelope is checked against. Every row carries `"corpus": "wide2"` and `n` up to 72, which is the in-file provenance marker. **Population statement**: *evidence citations in `corpus/` bind to the 72-face wide2 text-face population*; re-binding is a deliberate, signed act, never a silent regeneration |
| `domains.json` | `tools/regenerate_evidence.py` | measure → measurement domain for **every** row: what is measured (`domain`), whether it lives on the ink boundary or the centreline (`space`), the denominator (`reference`) and the subject glyph (`subject`). The evidence checker resolves a citation's domain against this sidecar: a citation that measures a different quantity, in a different space, or about a different glyph does not bind to the row however similar the names |
| `verdicts-46.json` | `tools/analyze_wide.py` | the same verdict bar over the earlier 46-face population, retained unchanged as the pre-adoption baseline `verdict-flips.json` is computed against. Bound to nothing: no module in `src/phene_type/` reads it |
| `verdicts-wide2.json` | `tools/measure_wide2.py` | the verdict bar over the widened population, computed independently of the runner. `verdicts.json` is the adopted copy |
| `verdict-flips.json` | `tools/measure_wide2.py` | every row whose verdict changed between the two populations, with both ranges |
| `analysis.md` | `tools/analyze_wide.py`, with the settling addendum appended by `tools/measure_settling.py` between marker comments | the readable verdict tables, the contradiction lists, the per-font failure log and every probe's method. Re-running `analyze_wide.py` alone rewrites the file and drops the addendum; re-run `measure_settling.py` after it |
| `population-band.json`, `population-band-classes.json` | `tools/measure_population_band.py` (`--by-class` for the second) | the population and per-class bands a gate scores against, with the method that computed them. **Checked by `tools/regenerate_all.py` stage (b.2)** |
| `population-pairgaps.json` | `tools/measure_population_pairgaps.py` | the population's shaped pair-gap distribution, the §c anchor. **Stage (b.2)** |
| `style-axes.json` | `tools/style_space.py` | `axes.yaml`'s content: the named style axes, their gearings and their stability class |
| `style-axis-names.json` | hand-written, read by `tools/style_space.py` | the prose name and orientation of each factor a human was willing to name |
| `MANIFEST.md` | hand-written | this file |

A face named in a tracked artifact is named by its neutral manifest `id` (`face-NN`), never by its key: the verdict rows' `argmin` / `argmax`, the readable analysis's extremes and failure log, and the drop-in tables under `refdata/metrics/`. `phene_type.model.population.face_ids` is the lookup. The two acquisition batches' fetch records (`_fetch.json`, `_fetch2.json`) are no longer tracked: every per-face fact they held -- the download, its digest, the instance location, the tags -- is in `fonts.yaml`, and `tools/measure_wide.load_corpus()` / `tools/measure_wide2.load_corpus2()` read the manifest instead.

## Gitignored caches

Every file below is a **per-face raw measurement table** — the reference-data tier, which BOUNDARIES §3 keeps out of version control — or a render. Each is fully regenerated by fetch + the tool named in `.gitignore` beside it, and every number a published claim argues from is an aggregate in a landed row or in a tracked artifact's own census.

| File | Written by | What it is |
| --- | --- | --- |
| `metrics.json`, `metrics-wide2.json` | `tools/measure_wide.py`, `tools/measure_wide2.py` | the base properties per face, over each population, with each probe's method note and per-font failure log |
| `settling.json`, `settling-wide2.json` | `tools/measure_settling.py`, `tools/measure_wide2.py` | the settling probes per face, the sub-population censuses, the settled provisional register |
| `faces.json` | `phene_type.model.population.write_face_index()`, `tools/fetch_fonts.py` | a generated cache of the manifest's tag columns, in the plain-JSON shape the batch tools want beside the fonts |
| `subsets.json` | `tools/select_subset.py` | the reference subset the selection rule lands on. A cache: every consumer runs `phene_type.evaluate.subsets` at run time |
| `style-space.json` | `tools/style_space.py` | the correlation/factor study: matrix report, correlations, loadings, scores, stability, envelopes |
| one `<probe>.json` per measurement probe | the probe of that name, `tools/measure_*.py` | that probe's per-face readings. `.gitignore` names each one with the tool that rewrites it |
| `corner-orientation.json` | `tools/measure_corner_orientation.py` | the corner-orientation probe's census per terminal and class, its pre-registered method and readings, our builds' readings, and its verdict rows with their domains. **Untracked** and regenerated locally by its probe; the batch tests that read its census skip when it is absent |
| `terminal-cut.json` | `tools/measure_terminal_cut.py` | the terminal-cut probe's census per terminal and class, its pre-registered method and readings, our builds' readings, its verdict rows with their domains, and the rows it held with the reasons they did not land. **Untracked** and regenerated locally by its probe; the batch tests that read its census skip when it is absent |
| `question-tail.json` | `tools/measure_question_tail.py` | the question-tail probe's per-face readings. Untracked and regenerated locally by its probe; nothing reads the file — its tests read `verdicts.json` |
| `serif-eval.json` | `tools/eval_serif.py` | distances from our glyphs to the references — a build product, not a property of any face |
| `debug/` | `tools/debug_wide_overlay.py`, `tools/debug_settling_overlay.py` | one PNG per (face, probe): the outline with the scanlines the probe used and the feature it located drawn on top, with the resulting number printed |

## Regenerating

The evidence artifacts are regenerated **whole**, from the probes, in one command. They are not built up piecemeal, no probe appends to them, and no row's position in the file means anything — rows are written sorted by measure name, and each row's `batch` string says only **which tool produced it**.

```
python tools/fetch_fonts.py                  # the corpus
python tools/regenerate_evidence.py          # -> verdicts.json, domains.json
python tools/regenerate_evidence.py --check  # regenerate, assert identity
python tools/regenerate_all.py --stages b    # both halves of stage (b)
```

Stage (b) of `tools/regenerate_all.py` has a second half, **(b.2)**: the tracked population tables the twenty-probe order excludes because they land no verdict ROW — `population-band.json`, `population-band-classes.json`, `population-pairgaps.json` and `refdata/metrics/counter-areas.json`. In check mode each tool writes into a temporary directory and the bytes are compared; `--write` points it at the tracked path. The counter-area table is measured over the manifest's drop-in group, so a run given `--expect-absent` says it did not check that one rather than reporting a difference it cannot own.

`--check` regenerates into a temporary directory and asserts *object* identity with the tracked files: the same set of measures, every row equal field for field, the same domain entries and the same domains header. A row no probe produces is reported as an **orphan** — never silently dropped and never silently kept — because retiring a row retires the citations bound to it, and that is a decision taken deliberately. `tests/test_evidence_runner.py` runs the check in CI.

The readable analyses and the study artifacts have their own commands:

```
python tools/measure_wide.py --verify        # reproduce the known faces
python tools/measure_wide.py                 # -> metrics.json
python tools/analyze_wide.py                 # -> verdicts-46.json, analysis.md
python tools/measure_settling.py --verify    # check the settling probes
python tools/measure_settling.py --remeasure # -> settling.json, + the addendum
python tools/measure_wide2.py                # -> the widened population's files
python tools/style_space.py                  # -> style-space, style-axes, STYLE-SPACE.md
python tools/debug_wide_overlay.py --all
python tools/debug_settling_overlay.py
```

Every individual probe reproduces its own published aggregates with `--check` against the table pre-registered in its source, and `tools/regenerate_evidence.py --check` runs all of them at once.
