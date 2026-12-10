# The public Python API

`phene_type.api` is the entire supported Python surface of this project. This document is the **contract**: what is in it, what is deliberately not, and what "stable" is allowed to mean before 1.0.

The **reference documentation is the docstrings** — `help(phene_type.api)`, or read `src/phene_type/api.py`, which is written to be read. This file does not repeat them. Renderer authors want `docs/RENDERERS.md`.

```python
from phene_type import api

corpus = api.load_corpus()                       # descriptions + ledger
genome = api.load_genome("neutral-grotesque")    # a style
result = api.build(corpus, genome, renderer="grotesque")
api.save_font(result.font, "phene_type.otf")
```

## 1. The surface

**Forty-one names**: nineteen you call (one of them a base class you subclass), twenty-one types you need in order to write a signature, and `__version__`.  The groups are `docs/BOUNDARIES.md`'s data tiers read left to right: descriptions, observations and style in; a font out; measurements about it on the side.

### Loading — descriptions, ledger and style in

| name | one line |
|---|---|
| `load_corpus(root=None, *, ledger=None)` | Descriptions (the corpus tier) joined to an observation ledger (the observation tier). No argument means the shipped corpus: 101 characters, read as `corpus.characters` |
| `load_genome(name_or_path, *, preview=False)` | A style genome (the style tier) by shipped name (`"humanist"`) or by path to a YAML file of your own; with `preview=True`, a preview genome by name (below) |
| `load_axes(root=None)` | The axis registry (`corpus/axes.yaml`): the shared knobs, what each one gears, and the gearings it records but refuses |
| `shipped_genomes()` | The genome names that ship, sorted: the five sans genomes and the slab serif `serif-slab` |
| `preview_genomes()` | The preview genome names — installed so they can be tried, **not** shipped: `()` at present |

Each genome names the renderer it is drawn by (`genome.renderer`): `grotesque` for the sans genomes, `serif` for `serif-slab`. Build it with that one unless you mean another; the command line does so by default (decided 2026-12-07: with no `--renderer`, `phene-type build --genome` and `phene-type eval` take the genome's own renderer, and an explicit `--renderer` still wins).

```python
genome = api.load_genome("serif-slab")
result = api.build(corpus, genome, renderer=genome.renderer)   # "serif"
```

#### Previews

A **preview** is a draft genome installed with the package so that it can be built, but not shipped: it has not met the bar its own round set, and it is kept outside everything that says "shipped" — `shipped_genomes()`, the specimen sign-off and the tier gates' record. Its outlines may change more than a shipped genome's, and nothing in §3 covers how it looks. There is none at present: `serif-slab`, the one preview, met the project's 0.75 serif bar (`TEST-PLAN.md`, the decision of 2026-12-05) and shipped on 2026-12-07.

The door is explicit on purpose: a preview is never reached by its bare name (`load_genome(name)` raises and says how to ask for it), so nobody gets one without asking for it by that word: `load_genome(name, preview=True)`, built with `renderer=genome.renderer` and, by convention, a family name ending `Preview`. On the command line, `phene-type build --preview NAME` does the same, with the genome's own renderer, a family name ending `Preview` and a console line saying what it is; while `preview_genomes()` is empty it refuses every name. The other serif draft, `serif-transitional`, is not a preview and is not installed; from a source checkout it loads by path, `load_genome("genomes/draft/serif-transitional.yaml")`, like any genome of your own.

### Checking

| name | one line |
|---|---|
| `validate(corpus, genome=None)` | Every static rule; returns all findings, errors and warnings together. Always the full rule set — the relaxations below are for `resolve` and `build` |
| `format_diagnostics(diagnostics)` | Render findings as the block the `PheneType` command prints |

### The pipeline — a font out

| name | one line |
|---|---|
| `resolve(corpus, genome, *, seed=None, validate="full", glyphs=None)` | Genome applied to descriptions: concrete skeletons, plus the diagnostics the run produced. `validate` is the static rule set run first — `"full"`, `"structural"` or `"none"` (below); `glyphs` restricts the run to the characters you name |
| `build(corpus, genome, *, renderer=…, seed=…, family=…, version=…, epoch=…, validate="full", glyphs=None)` | resolve → render → hygiene → space → kern → compile, keeping every intermediate. `validate` and `glyphs` as for `resolve` |
| `save_font(font, path)` | Write a compiled font, creating parent directories; returns the path |
| `to_svg_path(contours, *, precision=2)` | Built contours (`result.outlines[name]`) as an SVG path `d` string — M/C/Z, **font units, y up**, so the caller flips y |

### Genomes — what the dials are, and turning them

| name | one line |
|---|---|
| `describe_genome(genome, *, corpus=None)` | Every settable value of a genome as a `Dial`: its dotted `path`, its `value`, its `kind`, and the observed population range where the observation tier binds one |
| `Dial` | `path`, `value`, `kind`, and `low` / `high` / `neutral` where there is a band (all `None` where there is not) |
| `Genome.with_params(mapping)` | A copy with the named dotted paths set. Not in `__all__` — it is a method of the `Genome` you already have — but it is covered by the contract below |

#### Shared knobs

An axis is one number that moves several correlated dials at once. The registry says which, and the gearing is applied as the genome loads, so a geared genome is an ordinary genome by the time anything else sees it.

```python
>>> from phene_type import api
>>> genome = api.load_genome("demo-contrast")        # axes: {contrast: 0.8}
>>> geared = genome.with_params({"axes.contrast": 0.2})
>>> for dial in api.describe_genome(geared):
...     if dial.kind.startswith("axis:"):
...         print(f"{dial.path:<24} {dial.value:.4f}  {dial.kind}")
roles.bowl.weight        1.0401  axis:contrast
roles.crossbar.height    0.5291  axis:contrast
roles.crossbar.weight    0.7501  axis:contrast
weights.contrast         0.7980  axis:contrast
```

At `contrast` 0.2 the bars are heavy and the rounds are light — near monoline; at 0.8 the bars thin to 0.54, the rounds thicken to 1.11 and the round's thin stroke falls to 0.52 of its thick (`weights.contrast`), which is what stroke modulation is. `dial.kind` is `"axis:<name>"` for a dial the axis geared and the plain block name for every other, so "what did that knob move?" is answerable from the description alone.

Each individual parameter stays yours. Turn one directly — `with_params({"roles.bowl.weight": 1.05})` — and it stops being geared: it becomes your number, exactly as an `off-axis(...)` pin in the file would be. A genome *file* that states a driven parameter beside its axis must say which it meant, spelling the pin `off-axis(<value>)`; a bare number there is a load error naming the parameter. `axes.contrast` outside `[0, 1]` leaves the observed envelope and is written `"beyond-observed(1.3)"`.

`widths.scale` is the other shared knob: `with_params({"widths.scale": 0.8})` gives you the same font narrower, with its strokes kept. It scales the white of each width and not its ink — a width whose glyphs a horizontal cut crosses `k` times is drawn `k × stem + scale × (width − k × stem)` wide, so an n's two stems keep their weight and only its counter narrows, which is what a type family's condensed and wide members do. How many strokes a width holds is read off the glyphs themselves, so the build applies the scale: `genome.widths` stays the table the genome states, and the width a glyph is drawn at is its frame, `result.resolved["n"].frame.body_right`. It defaults to `1.0`, which is the exact identity — the shipped fonts are byte-identical with it in place.

A width that is a multiple of the stem is stated as one, stays one when the stem moves, and is not a width `widths.scale` scales. The genome file spells it `i@width: stems(1.175)` (`docs/DESCRIPTION-SPEC.md`, genome format); the shipped genomes state eight widths this way — the i, the j, the period and colon, the apostrophe, the closing single and double quotes and the grave — so turning the weight thickens them with the n:

```python
>>> genome = api.load_genome("neutral-grotesque")
>>> heavy = genome.with_params({"weights.stem": 119})     # x1.4
>>> genome.widths["i@width"], heavy.widths["i@width"]
(0.0999, 0.1398)
>>> genome.with_params({"widths.scale": 0.7}).widths["i@width"]
0.0999
```

`describe_genome` reports such a dial's em value with `kind="stems"`. Set it by hand — `with_params({"widths.i@width": 0.12})` — and it becomes your number in ems from then on, an ordinary width that `widths.scale` draws like the others, exactly as a hand-set geared dial stops being geared.

### Renderers — the engine tier, pluggable

| name | one line |
|---|---|
| `Renderer` | The ABC to subclass: one `render(glyph) -> RenderedGlyph` method and a `name` |
| `register_renderer(cls)` | Register a renderer class under its `name`; usable as a decorator |
| `renderers()` | Every registered renderer name, including entry-point plugins |
| `renderers.edge_profile(contours, glyph, *, band=…, rows=…)` | The exact ARCHITECTURE §10 edge profile a `RenderedGlyph` must carry |
| `renderers.PROFILE_ROWS`, `renderers.DEFAULT_BAND` | The fixed row count of a profile, and the shipped neutral genome's spacing band in x-heights |
| `renderers.Relaxations(ink_reach=0.0, topology="preserved")` | What a renderer declares it does differently from the default contract, set on the class as `relaxes`; the build's checks hold it to it (`docs/RENDERERS.md` §8) |
| `renderers.describe(renderer)`, `renderers.showcase()` | What a renderer (name, class or instance) declares — a frozen `renderers.RendererInfo` of `name`, `tier`, `relaxes`, read off the class — and the registered names whose tier is `"showcase"` |
| `renderers.geometry_seed(glyph, salt=0)`, `renderers.value_noise(seed, channel, t)`, `renderers.value_noise_2d(seed, channel, x, y)` | Deterministic noise for a renderer: a 64-bit seed read off the glyph's own centrelines (no name, no id), and smooth lattice noise in [-1, 1] from it. `docs/RENDERERS.md` §9 |
| `renderers.deform(glyph, field, *, subdivide=4)` | A `ResolvedGlyph` redrawn through one point mapping, its junctions, terminals and counter mouths moved with its centrelines, for a renderer that reshapes the skeleton before stroking it (`docs/RENDERERS.md` §10) |
| `renderers.ink_pieces(outline)`, `renderers.stroke_components(glyph)` | How many separate pieces of ink a cleaned outline draws, and how many connected strokes a `ResolvedGlyph`'s skeleton has (segments joined through a junction or a shared end point). Under `topology="preserved"` the first is never more than the second on a shipped drawing; a reading to run, not a build check (`docs/RENDERERS.md` §6) |

`renderers` is a callable namespace: `renderers()` is the registry, and the attributes above are the renderer *author's* corner of it. The first three were top-level names (`api.edge_profile`, `api.PROFILE_ROWS`, `api.DEFAULT_BAND`) until this release; the old spellings still import and emit a `DeprecationWarning` naming the new one, and go in the next minor release.

### Measuring — against the reference-data tier, when it is present

| name | one line |
|---|---|
| `evaluate(result, *, refdata="refdata", references=None)` | TEST-PLAN §a (shape vs references) and §b (junction density), plus the structural checks. Refuses a build drawn by a showcase renderer with `NotScoredError` (`docs/RENDERERS.md` §8) |
| `evaluate_skeleton(resolved, *, genome=None)` | Tier 1 (`docs/research/EVALUATION-POPULATION.md` §2.2): the *resolved skeleton* against the wide corpus's population rows, renderer-free — a `SkeletonReport` of z-scores and band membership per measure, its headline the share of INVARIANT and BANDED measures the skeleton lands inside. Needs only the installed verdict artifacts, so it runs on a clean install |
| `glyph_shape(result, name)` | One built glyph as a comparable shape: contours plus the font's x-height |
| `compare_glyphs(a, b)` | Soft IoU, width-normalised soft IoU, HD95 and HD-max at matched x-height |

### Types

`BuildResult`, `Contour`, `Corpus`, `CubicSegment`, `Diagnostic`, `Dial`, `EdgeProfile`, `GateReport`, `Genome`, `GlyphShape`, `Point`, `RenderedGlyph`, `ResolveResult`, `ResolvedGlyph`, `ShapeComparison`, `SkeletonReport`, `PheneTypeError`, `UnsupportedTerminal`, `ContractError`, `FrameError`, `NotScoredError` — plus `__version__`. `NotScoredError` is what `evaluate` raises for a showcase build: a `PheneTypeError` but not a `ContractError`, so a caller can tell "not scored, by design" from a build that failed.

### Renamed this release: `Character`, `corpus.characters`

The corpus describes **characters**, not letters: twenty-four of its seventy-nine entries are digits and punctuation. `Letter` is now `Character` and `corpus.letters` is now `corpus.characters`. Both old spellings still work and emit a `DeprecationWarning` naming the new one, for one release. "Glyph" keeps its own job throughout: the *shape* a renderer draws from one character.

## 2. What is deliberately **not** public

Not an oversight in any of these cases. Each is reachable — this is Python — but under the internal rule of §3: it may move without notice.

| workflow | where it lives | why it is not public |
|---|---|---|
| `lint` (§10.7 / V2 F4 + the F6 census) | `phene_type.schema.lint` | `validate()` already runs the lint gate as part of its rule set. A second, differently-shaped way to ask the same question is how two answers start to disagree |
| `evidence` (F5 citation audit) | `phene_type.schema.evidence_check` | Keyed to the wide-corpus verdict artifacts, which BOUNDARIES §1 puts in the reference-data tier, "append-only, population-stamped". An API promise over a deliberately-churning artifact is a promise that will be broken |
| `ledger` (F10 magnitudes, F11 integrity) | `phene_type.schema.magnitudes`, `phene_type.schema.ledger_check` | Both gates already run inside `validate()` for a corpus that carries a ledger. The census on top is curation tooling for whoever maintains the observation tier |
| prose (`describe.py`) | `tools/describe.py`, outside the package | It walks *raw YAML*, not the typed model, and its output is an audit instrument: the braces in its prose are its own debt register. Its format is meant to change the moment the language gains a construct |
| §c spacing, §d rhythm | `phene_type.evaluate.spacing_eval`, `phene_type.evaluate.rhythm` | They score a *compiled* font against `refdata/metrics/` bands that BOUNDARIES §3 records as not regenerable by a third party at all. First candidate for promotion if anyone asks |
| tier 2, the ink envelope | `phene_type.evaluate.envelope` | Scores a renderer/genome pair's ink against the consensus of the wide corpus (`docs/research/EVALUATION-POPULATION.md` §2.3), which needs the 75 wide faces on disk — the same reason §c and §d are not public. `phene-type eval` writes `envelope.{json,md}`; the population band it reads is an untracked aggregate, never installed. Since 2026-09-07 the same report also carries a **report-only class reading** beside the population's (§4.5) — the genome's own class band, gating nothing — which needs a second untracked aggregate and so stays internal for the same reason. Tier 1, which needs only the installed verdict artifacts, *is* public: `evaluate_skeleton` |
| specimen sheets | `phene_type.evaluate.specimen` | Six PNG sheets — glyphset, junctions, skeleton, waterfall, spacing, texture — plus one `compare-<glyph>.png` per glyph, whose layout is a research artifact. `phene-type build --specimens` and `phene-type eval` write them; the API does not promise their filenames |
| report writers (`gates.write`) | `phene_type.evaluate.gates` | Fixed filenames for the CLI's benefit. `GateReport.to_json()` is public through the object |
| the spacing and kerning policies | `phene_type.spacing` | `build()` reads them from the genome. Overriding them is a research move (sweeping the kerning dead zone) with types that are still moving |
| the reference-font manifest (`fonts check`) | `phene_type.fonts` | Reads `refdata/fonts.yaml` — every face a *derivation* needs, with its licence, source, digests and role (BOUNDARIES §2 rule 7). `refdata/` is not installed, so an installed copy has no manifest and no population; this is a maintainer's tool like `lint` and `evidence`, and `phene-type fonts check` is the one subcommand that is *expected* to fail on a clean clone. `evaluate/envelope` reads the population's membership from it, and so do the probe tools' `bound_population()` |

The CLI's four curation subcommands (`lint`, `evidence`, `ledger`, `fonts check`) import those modules directly and say so in a comment.

**What the other four subcommands prove, stated exactly** (corrected 2026-09-03 by the documentation status sweep; the earlier wording — *"the other four subcommands are written against `phene_type.api` and nothing else, which is the API's sufficiency proof: anything `PheneType` can do, you can do"* — overclaimed, and the overclaim is recorded rather than quietly dropped):

* **Every pipeline step goes through `phene_type.api` and nothing else.** Loading a corpus, loading a genome, resolving, building, saving a font, scoring §a/§b — `validate`, `build`, `eval` and `eval-skeletons` reach those only through `api`. That is the sufficiency claim that holds, and it is the one a third party needs: **the whole pipeline is reachable.**
* **They reach past the API for exactly the extras this table calls internal, and only for those**, each at the point of use with a comment naming this section: `build --specimens` and `eval` import `phene_type.evaluate.specimen`; `eval` also imports `phene_type.build.features` and `phene_type.evaluate.{gates, rhythm, spacing_eval}` for §c, §d and the report writers; `eval-skeletons` imports `phene_type.resolver.dump` for the canonical-JSON dump. `validate` is API-only.
* So the honest reading is: **anything `PheneType` can do to produce a font you can do; the research instrumentation around it is deliberately not promised.** A third party who wants §c, §d, the specimen sheets or the skeleton dump is writing against internals and should expect them to move — which is what §3 says, and is why they are in the table above.

## 3. What "stable" means

These rules hold from the first published release, `0.1.0`, on. Before 1.0 they are the whole promise:

1. **Public is a location, not an annotation.** A name is public if and only if it is in `phene_type.api.__all__`. Everything else — every other module, every underscore-prefixed name, every attribute a public object happens to expose that is not documented in its docstring — is internal and may move, change shape or disappear in any release, including a patch release.
2. **A public name is not removed or renamed silently.** Removal or an incompatible change of signature happens in a minor release, and only after at least one minor release in which the old spelling still works and emits a `DeprecationWarning` naming the replacement.
3. **Adding is always allowed.** New names, new keyword arguments with defaults, and new fields at the end of a returned dataclass are minor releases and do not deprecate anything. Read returned dataclasses by attribute, not by unpacking.
4. **Geometry is not covered by this contract.** The corpus, the ledger and the renderers are research artifacts under active measurement: a build's *outlines* may change in any release. What is stable is the *shape of the call*, not the shape of the glyph. Pin a version if you need pixel stability, and see `docs/STATUS.md` for what is moving.
5. **`__version__` is the truth.** `phene_type.api.__version__` and `pyproject.toml` are the same string.

## 4. Things worth knowing before you build against it

* **`evaluate()`'s §a needs reference fonts that are not distributed.** BOUNDARIES §3 keeps the reference-data tier unpublished, so an installed copy has no `refdata/`. The report is honest about it — `references` empty, `shape` `{}` — and §b and the structural checks still run. To measure shape without them, use `glyph_shape` + `compare_glyphs` on two builds of your own.
* **`evaluate(references=…)` is how you score against *your own* faces**, and it is the seam to reach for whenever the shipped three are the wrong references — as they are for any face that is not a grotesque. It takes `(label, font)` pairs and leaves the counter means where `refdata` says, so §a runs unchanged against a set you chose. The worked case is a serif build scored against three OFL serif faces through this argument, with the shipped gate untouched. **One rough edge, recorded rather than smoothed:** the `font` object those pairs need is opened by `phene_type.evaluate.raster.load_font`, which is internal under §3, so there is no public way to open the face you want to compare against.
* **Renderer authors: `docs/RENDERERS.md` §7 lists what this API does not carry.** Seven things a print-quality renderer needs — stroke expansion, the §7.1 weight law, boolean ops, a stroke's local half-width, the glyph's frame *kind*, a stroke end that is also a junction, and the reference-face loader above — are internal today, each with the seam the shipped renderers use named beside it. The list is the dogfood record of building a third renderer against this contract, and every row is a candidate for promotion.
* **Building from your own descriptions.** `build()` and `resolve()` take `validate=`, which chooses how much is checked before anything is drawn. Two kinds of rule are bundled behind that one word:

  * **Structural** rules say a description is *well formed* — the keys are known, nodes and edges resolve, the placement grammar parses, loop boxes are ordered, counters are bounded, alternates are consistent, and the genome names registry-known parameters and widths. Without them the resolver crashes or draws nonsense.
  * **Authorship** rules are *this project's* discipline — a description carries no numeric literal (every magnitude is a ledger row or a genome value), every degree of freedom cites an evidence row, the observation ledger is internally consistent, the identity layer stays number-free, the coarse-literal lint, the line budget, stage isolation. They are what makes the shipped numbers reproducible; they say nothing about whether a description can be drawn.

  The levels, then:

  | `validate=` | runs | for |
  |---|---|---|
  | `"full"` (default) | structural + authorship | this repository's corpus, and anyone who wants the same guarantees |
  | `"structural"` | structural only | **characters you wrote yourself.** They are checked for well-formedness and nothing else |
  | `"none"` | nothing | a corpus you already trust, or a bisect. The resolver still raises on input it genuinely cannot resolve |

  ```python
  mine = api.load_corpus("~/my-corpus")
  genome = api.load_genome("neutral-grotesque")
  result = api.build(mine, genome, renderer="grotesque", validate="structural")
  ```

  The same switch is on the command line: `phene-type build --validate structural`. The level changes what is *checked*, never what is *drawn* — a corpus that passes `"full"` builds byte-identically at all three.

* **Build one glyph.** `glyphs=` restricts every stage after the resolver, so the round trip while you are drawing is a fraction of a second rather than the whole corpus. Kerning sees only the pairs among the set you name — for one glyph, none.

  ```python
  result = api.build(corpus, genome, renderer="grotesque", glyphs=["a"])
  print(sorted(result.outlines))           # ['a']
  api.save_font(result.font, "just-a.otf")
  ```

  A name the corpus does not describe raises rather than quietly building one glyph fewer. Validation is unaffected: the whole corpus is still checked, because a rule set run over a subset is a different rule set.

* **Get an SVG path.** `to_svg_path` serialises the cubic contours a build hands back. Coordinates stay in **font units with y up**, so the caller supplies the flip — nothing is silently transformed underneath you.

  ```python
  d = api.to_svg_path(result.outlines["a"])
  upm = int(genome.metrics["upm"])
  svg = (f'<svg viewBox="0 0 {upm} {upm}"><g transform="translate(0,{upm}) '
         f'scale(1,-1)"><path d="{d}"/></g></svg>')
  ```

* **Inspect and vary a genome.** `describe_genome` answers "what can I turn?"; `Genome.with_params` turns one and hands back a copy, so a sweep is a comprehension. A dial carries the observed population range where the observation tier binds one to it, and `None` where nobody has measured it.

  ```python
  dials = api.describe_genome(genome)
  for dial in dials:
      if dial.low is not None and dial.kind == "roles":
          print(dial.path, dial.value, (dial.low, dial.high))
  wider = genome.with_params({"metrics.x_height": 540.0})
  sweep = [genome.with_params({"roles.bowl.weight": w})
           for w in (1.0, 1.05, 1.10)]
  ```

  A `tunables.*` dial's `value` is the **delta** the genome file states and its band is on `neutral + value`; everywhere else the value is the number itself and `neutral` is `None`. A path the genome does not have raises, naming the nearest ones it does.

* **Diagnostics are data, not output.** `validate()`, `resolve()` and `BuildResult.diagnostics` return findings; nothing is printed and nothing is swallowed. Test `d.severity == "error"` to decide whether to proceed.
* **Determinism.** Same corpus, same genome, same seed, same renderer, same `epoch` ⇒ byte-identical OTF. `build(..., epoch=…)` is what pins the `head` timestamps; `SOURCE_DATE_EPOCH` is read when it is `None`.
* **The renderer registry is the one process-global.** `build()` takes a renderer *instance* as well as a name precisely so that nothing forces you to touch it. See `docs/RENDERERS.md`.
* **Errors.** Everything the engine raises *about content* — a malformed corpus, an unsatisfiable genome, a construct no renderer implements — derives from `PheneTypeError`. Two deliberate exceptions, both idiomatic Python rather than engine failures: a corpus or genome file that is not there raises `FileNotFoundError` naming the path, and an unknown renderer name raises `KeyError` naming what *is* available. A renderer that breaks a contract check the build runs on its output raises `ContractError` (`FrameError` for ink past its reach box), also a `PheneTypeError`.
