# Contributing

## Install

```
python3 -m venv .venv && .venv/bin/pip install -c constraints.txt -e '.[dev,eval]'
```

`[dev]` brings the test suite's dependencies; `[eval]` adds the specimen sheets and the scoring. Neither needs a font binary or a network. `constraints.txt` holds the numpy, fontTools and skia-pathops versions the tracked measurements were produced with, which the evidence runner's exact comparison needs; CI installs the same way.

## Run the suite

```
.venv/bin/pytest                 # the fast suite — what a change runs
.venv/bin/pytest -m release      # doc consistency, provenance, runner identity
.venv/bin/pytest -m slow         # needs the reference fonts on disk
.venv/bin/pytest -m ""           # everything
```

`-n auto` and `-m "not release and not slow"` are already in `pyproject.toml`, so the bare command is the fast one: minutes, not seconds, with no font binary and no network (`docs/STATUS.md` gives its size). The `release` selection runs in a few minutes; run it before publishing, not on every change. One of its tests times the playground under the browser's engine and needs Node and `python tools/fetch_site_engine.py` (npm and a network, once); without them it skips. The `slow` selection needs `python tools/fetch_fonts.py` to have run.

`docs/TEST-PLAN.md` describes what is tested and why.

## Re-record after a change that moves a shape

```
.venv/bin/python tools/rerecord.py          # against HEAD; --before REF for another commit
```

This is the one way to re-record. A change that moves an outline on purpose leaves tracked files that only tools write: the generated genomes, `tests/fixtures/build-digests.json`, the README's figures and numbers table, the population gates' record and the table in `docs/STATUS.md`. `tools/rerecord.py` rewrites every one of them in dependency order (the population gates only when no recorded bar would be lowered, and tier 2 only when the reference fonts are on disk; it says so when it skips), prints which charstrings moved in which build against the commit before, and writes the specimen sheets (`build/signoff/`) and one image per moved build of only the glyphs that moved, before beside after (`build/rerecord/`). Look at the images, then run `tools/regenerate_all.py` (every default stage reads IDENTICAL) and the fast suite. The diff of the recorded files is part of the change. A change signs no sheet: sheets are signed once per release (`docs/RELEASING.md`), so until then the release suite's sign-off test reads red for every build whose outlines moved, and that is expected.

## Add a character

1. Write `corpus/<name>.yaml` against `docs/DESCRIPTION-SPEC.md`: topology, roles, metric-relative placement, alternates — and **no numbers**. Every magnitude is either a ledger row or a genome value.
2. Run `.venv/bin/phene-type validate` and `.venv/bin/phene-type lint --gate`. Any magnitude you were tempted to write is a missing ledger row; add it to `observations/observed.yaml` with its provenance, or leave it as a seed saying which probe would measure it.
3. Build and look at it: `.venv/bin/phene-type build --genome neutral-grotesque --renderer grotesque`, then run the fast suite.

## Add a renderer

`docs/RENDERERS.md` is the contract and carries a complete worked renderer that the suite executes. A renderer is a pure, deterministic function from a resolved skeleton to closed cubic contours, registered with `api.register_renderer`; the author-facing helpers are under `api.renderers`.

## Add a probe

A probe measures one question over the reference population and lands its answer as ledger rows. Subclass `tools/probe.py`'s `Probe`, declare its method and expected values, and register it in `PROBES`. `tools/README.md` §"Writing a probe" is the walkthrough.

## Rules a change is held to

* **Measure before you make the rule.** A probe's method — what is measured, over which fonts, and what result would count as a refusal — is committed before the run. A rule written after seeing the numbers is a rule fitted to them.
* **A lowered bar is reverted, not argued.** If a change needs a threshold, a cap or a budget relaxed to pass, the change comes out and the gate stays where it is.
* **Say what is outside the band as plainly as what is inside.** A change that reports only its improvements has not reported its result. A refusal with numbers is a result, and it belongs in the file that would have carried the change.

## The two publication guards

* **No reference font may be named outside `refdata/fonts.yaml`.** Not in code, tests, docs, a generated artifact, the ignore rules or the CI workflow: refer to a face by its role, and where an artifact must point at one face, by the neutral `face-NN` id the manifest gives it (`tests/test_face_names.py`).
* **No font binary may be committed, anywhere.** `.gitignore` and the CI tripwire both stop it. The two proprietary reference fonts are local-measurement-only and must never be redistributed (`refdata/LICENSE-NOTES.md`).

Both run in the fast suite (`tests/test_face_names.py`, `tests/test_publication_guards.py`), so a change that breaks one fails before it is sent.

## Releasing

[`docs/RELEASING.md`](docs/RELEASING.md) is the procedure: export the tracked tree at the release commit into a fresh repository without history, check it against the never-rules and the release suite. [`CHANGELOG.md`](CHANGELOG.md) gets an entry per release.

## Licensing of contributions

PheneType has a **single copyright holder**, which is what preserves the ability to relicense later; once an unattributed contribution lands it is gone. So there is one requirement, and it is not optional.

**Sign off every commit** under the [Developer Certificate of Origin 1.1](https://developercertificate.org/):

```
git commit -s
```

which appends `Signed-off-by: Your Name <your@email>`. By signing off you certify the DCO's terms: that you wrote the change, or have the right to submit it under the licence covering the path you touched.

Contributions are licensed under the licence governing that path:

* `corpus/**` — CC BY-SA 4.0 (`LICENSE-CORPUS`)
* everything else — Apache-2.0 (`LICENSE`)

`LICENSING.md` is the full path map.
