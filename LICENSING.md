# Licensing

**Copyright 2026 Lumination Labs.**

PheneType is published under **two** licences, split along the tier boundary that `docs/BOUNDARIES.md` §1 already draws. The split is not decorative: the corpus is the crown jewel and carries a share-alike condition, and everything else is permissive so that it can actually be used.

| | licence | file |
|---|---|---|
| **The corpus** — `corpus/**` | CC BY-SA 4.0, **plus the output exception** | `LICENSE-CORPUS` |
| **Everything else** | Apache-2.0 | `LICENSE` |

SPDX, for the whole distribution: `Apache-2.0 AND CC-BY-SA-4.0`.

## The one rule most people need

**Fonts you build with PheneType are yours.** Output — fonts, outlines, glyph geometry, rasters, specimens — is unencumbered. Sell it, embed it, close it, relicense it. No attribution, no share-alike, no obligation of any kind flows from the corpus licence into anything the engine draws.

The share-alike condition reaches the *descriptions*, never the type drawn from them. The binding text is the **output exception** at the top of `LICENSE-CORPUS`.

## Path map

Every tracked path, and what governs it.

### CC BY-SA 4.0 + output exception (`LICENSE-CORPUS`)

```
corpus/**          the 79 letterform descriptions, identity.yaml,
                            alternate-conflicts.yaml, axes.yaml,
                            params.yaml
```

The corpus tier. Topology, roles, relations, junction kinds, variants, symmetry, derivations, devices, and the DOF declarations. Number-free by construction (F10).

Extend it, fork it, port it to another description format, and your version ships under the same terms. Attribution string is suggested in `LICENSE-CORPUS`.

### Apache-2.0 (`LICENSE`)

```
src/phene_type/**           the engine — resolver, renderers, evaluation,
                            spacing, kerning, hygiene, schema, build, CLI
genomes/shipped/**          the five shipped style genomes  } shipped as
                                                           } phene_type_genomes
genomes/draft/serif-slab.yaml  the slab-serif PREVIEW, installed as
                            phene_type_preview_genomes, not shipped
genomes/draft/**            the other serif draft, not installed
observations/**             the observation ledger (observed.yaml)
refdata/wide/verdicts.json  the bound verdict artifact  } shipped as
refdata/wide/domains.json   its domain sidecar          } phene_type_refdata
refdata/**                  the remaining tracked aggregates and analyses
tools/**                    measurement probes and build tooling
tests/**                    the suite
site/**                     the web playground; see the note on
                            site/py/pathops/ below
docs/**                     all documentation
axes.yaml, pyproject.toml, README.md, .github/**
```

`site/py/pathops/` is this project's file under Apache-2.0, and it contains a Python translation of parts of skia-pathops, which is BSD 3-Clause; that licence's text and copyright notice are in the file's header, and `NOTICE` records it.

Three of these are deliberately **not** share-alike, and the reasons are worth stating because they look like oversights:

* **The observation ledger** (`observations/observed.yaml`) is a factual database — population measurements, not authorship. In the United States facts are not copyrightable at all, so a share-alike condition on it would be largely unenforceable; more to the point, `docs/BOUNDARIES.md` §1 designs the ledger to be **separable and swappable**, so that a third party can keep the corpus and bring their own population. Copylefting it would contradict the charter it lives under.
* **The genomes** are opinions about style. The project wants them traded freely; friction there costs an ecosystem and protects nothing.
* **The engine** is permissive so it can be adopted, packaged and built upon without negotiation. Apache-2.0 rather than MIT for its explicit patent grant and its trademark clause.

## What is never distributed

The population's two proprietary drop-in faces -- the entries in `refdata/fonts.yaml` with `licence: proprietary`, which give their paths and their terms -- are copied from a local macOS installation **for local measurement only**. They are excluded by `.gitignore` (every font format, at any depth), excluded from the wheel by an explicit non-glob file list in `pyproject.toml`, and guarded by a pre-publish tripwire in `.github/workflows/ci.yml`. They are not redistributed in any form, under any licence, ever. See `refdata/LICENSE-NOTES.md` and `docs/BOUNDARIES.md` §3.

Every reference face's licence is recorded per face in `refdata/fonts.yaml`. No font file is distributed with PheneType, so no font licence's redistribution conditions (the OFL's notice and licence text among them) are triggered by anything this repository or its wheel contains.

Numeric measurements extracted from them are facts and are kept.

## Trademarks

Reference typefaces are named in exactly one tracked file, `refdata/fonts.yaml`, and there **descriptively**, to record what was measured against what. That record is what makes the results falsifiable, and `docs/BOUNDARIES.md` §3 requires the probes to publish for exactly that reason. Everywhere else -- the measurement record, the tools, the docs -- a face is referred to by its role or by the neutral `face-NN` id the manifest gives it.

No affiliation with, or endorsement by, any rights holder is claimed or implied. No rights in any third-party name or typeface design are granted by either licence here.

**Nothing outside the manifest names a reference face.** That is a rule, not a coincidence: `tests/test_face_names.py` gates every tracked file, and `tests/test_evidence_completion.py` gates what the wheel ships -- the engine under `src/phene_type/` and the shipped genomes under `genomes/shipped/` -- so a comment, an artifact or a genome name that reintroduces one fails the suite. The wheel carries the manifest itself (the ledger's face-name gate reads its alphabet from it) and no other file that names a face.

## Contributing

Contributions are accepted under the licence governing the path you touch — Apache-2.0 for the engine, CC BY-SA 4.0 for the corpus — and under the Developer Certificate of Origin (`CONTRIBUTING.md`).

The project has a single copyright holder, which is what preserves the ability to dual-licence or relicense later. Keeping that intact is why sign-off is required.

## Not legal advice

This file records a decision; it is not legal advice, and `docs/BOUNDARIES.md` §3 has always said the licence should get a professional read. The narrow question worth a lawyer's time is whether structural YAML descriptions of letterforms are copyrightable subject matter in a given jurisdiction. If they are not, the share-alike condition on the corpus is decorative and the project is effectively Apache-2.0 throughout. That question does not change anything written above; it changes only how much the condition is worth.
