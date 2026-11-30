# Status

Last updated: 2026-11-30. Every row below is a reading, not a target: run the command and the tree says it again.

| what | reading | command |
|---|---|---|
| corpus | 101 characters OK | `phene-type validate` |
| magnitudes in descriptions | 0 authored, 0 in the registry | `phene-type ledger --gate` |
| ledger | 297 rows, 9 unmeasured | `phene-type ledger --gate` |
| population evidence | 1,098 rows, 0 findings | `phene-type evidence` |
| shipped genomes | 5 | `python -c "from phene_type import api; print(api.shipped_genomes())"` |
| preview genomes | 1 (`serif-slab`; installed, not shipped, not signed, not in the tier record) | `python -c "from phene_type import api; print(api.preview_genomes())"` |
| renderers | 3 | `python -c "from phene_type import api; print(api.renderers())"` |
| reference fonts in place | 78 of 78 | `phene-type fonts check` |
| files naming a reference font outside `refdata/fonts.yaml` | 0 | `pytest tests/test_face_names.py` |
| fast suite | 1,741 tests | `pytest --collect-only -q` |
| specimen sign-off | 0 of 5 shipped builds signed on their current outlines; all five await the owner since the j's tail end came to stand level with its own bottom, the k's arm came to end inboard of the right limit, the f's and r's widths came to be read from their own rows and the f's hook end came to stand level with its crown (2026-11-30) | `python tools/specimen_signoff.py --check` |
| regeneration runner | 5 default stages, 8 with `--full --suite` | `python tools/regenerate_all.py --list` |

## The documentation, in reading order

1. [`README.md`](../README.md) — what the project is, install, the three entry paths.
2. [`API.md`](API.md) — the public Python surface, what is deliberately internal, and what "stable" may mean before 1.0.
3. [`ARCHITECTURE.md`](ARCHITECTURE.md) — the pipeline stages, `ResolvedGlyph`, the weight law, the design decisions.
4. [`BOUNDARIES.md`](BOUNDARIES.md) — the data tiers: which file is corpus, which is observation, which is style, which is code.
5. [`DESCRIPTION-SPEC.md`](DESCRIPTION-SPEC.md) — the description schema and the metric-relative placement frame. **Start here to write a character.**
6. [`RENDERERS.md`](RENDERERS.md) — the renderer contract, with a worked example the suite executes. **Start here to write a renderer.**
7. [`TEST-PLAN.md`](TEST-PLAN.md) — the gates that judge the work.
8. `STATUS.md` (this file) — where the project is.

Beside them: [`GLOSSARY.md`](GLOSSARY.md) maps every term to the industry-standard typographic one, [`research/`](research/README.md) holds the two open research questions, [`../CONTRIBUTING.md`](../CONTRIBUTING.md) is how to send a change, [`RELEASING.md`](RELEASING.md) how to publish a release as a fresh repository, [`../CHANGELOG.md`](../CHANGELOG.md) what each release holds and [`../AGENTS.md`](../AGENTS.md) the working agreements.

**Queued: [`PLAN.md`](PLAN.md).**
