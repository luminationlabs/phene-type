# Boundaries: what is corpus, what is observation, what is style, what is code

PheneType keeps four kinds of fact in four places, and one more that never ships. This page says which directory owns which kind, and states the rules that follow from the split. A third party can keep one tier and replace another wholesale; these lines are what make that mechanical.

## 1. Which directory owns which kind of fact

| tier | directory | contents | nature |
|---|---|---|---|
| **Corpus** | `corpus/` | the 101 character descriptions (`uppercase/`, `lowercase/`, `digits/`, `punctuation/`, `symbols/`), `identity.yaml`, `alternate-conflicts.yaml`, `axes.yaml`, `params.yaml` | structure only: topology, roles, relations, junction kinds, alternates, symmetry, derivations, devices, and the declaration that a freedom exists. **Number-free**, checkably: `phene_type.schema.magnitudes` walks the corpus and the registry and both read zero. |
| **Observations** | `observations/` | the **ledger** (`observed.yaml`) — measurements over the reference population; the binding table (`bindings.yaml`) — which row each `dof(<feature>)` reads and how; the envelope table (`envelopes.yaml`) — which row each style value is judged against | every magnitude the engine uses, stated as a population reading rather than a preference. Grows with the population; shrinks as the description language learns to state structure that a measurement used to stand in for. |
| **Style** | `genomes/`, `axes.yaml`, `presets/` | a **genome** is one style: a table of values inside the freedoms the corpus declares. `genomes/base.yaml` is the floor every genome inherits | opinions about where to sit inside the freedoms. |
| **Engine** | `src/phene_type/`, `tools/`, `tests/` | resolver, renderers, evaluation, measurement probes | code. |
| **Refdata** | `refdata/` | the font manifest, per-face raw measurements, verdict artifacts | the evidence base. Per-face raw measurements are **never published**; they are regenerated locally from the manifest. |

### The reference population

Three counts circulate and they are not the same number. One definition, used everywhere in these docs:

> **The population is the 72 faces** in `refdata/fonts.yaml` whose `roles:`
> include `population`. Every ledger row is measured over those 72.

The manifest lists **78** entries in all: the 72, plus five `consensus-extra` faces that join only the tier-2 raster consensus, plus one duplicate of a face already present in another format. The tier-2 ink envelope is scored against a third set, the **75** faces whose `affects:` includes `consensus-map` — the 70 redistributable population faces plus those five extras; the two proprietary drop-in faces are measured but never rasterized into a published consensus.

Say "the population" for 72. Name the other two sets when you mean them.

## 2. The rules the lines imply

1. **Identity is structural only.** No number is ever identity. A ledger INVARIANT is a population-stable observation, not an identity claim; the identity claim is the relation's existence in the description. *That* B's upper bowl is smaller is corpus; *0.94* is observation.
2. **The corpus must be complete as structure.** Keep `corpus/` and replace `observations/` wholesale — another population, or pure taste — and you get a different, equally valid font. The interface is one construct, `dof(<feature>)`: a description names a freedom, and `bindings.yaml` says which row it reads. The corpus names no ledger row and no population measure.
3. **The ledger lives outside the corpus**, in `observations/`, outside the corpus freeze hash.
4. **Single-glyph freedoms are legitimate**, always feature-named, never keyed by character identity.
5. **Correlation discovery is a first-class goal.** The knob hierarchy is axes → genome dials → per-glyph tunables, each with a ledger-suggested neutral, an envelope, and a marked road out (`beyond-observed()`). Which knobs co-move, and by how much, is what makes coarse control consistent.
6. **Evidence is population evidence.** Decisions are made against the whole curated population, never against hand-picked favourites. Where a small subset is useful — a replication set, a fit set, a comparison set — it is chosen algorithmically by a stated selection rule, its members are addressed by role rather than by name, and it may land on any faces at all.
7. **Every shipped number is reproducible from the population by anyone who clones.** A ledger value is read from a population row, computed by a stated expression over rows, or does not exist. A shipped genome is generated from the rows for its class, with any override named and reasoned. The repository ships no font files: it ships the manifest, a tool that fetches and checksums the open faces, instructions for dropping in the rest, and one command that rebuilds the evidence artifacts, the ledger's derived values, the genomes and the fonts and asserts identity with what is tracked.
8. **No reference font is named anywhere except `refdata/fonts.yaml`.** Descriptions, ledger prose, genomes and docs address faces by role.

Earlier revisions of this page carried the publication profile, the sequencing plan, the original framing and two change records; those are decision history and are no longer here.
