# PheneType

**Build typefaces from character structure, measured data and style parameters.**

PheneType builds real OTF fonts from two inputs that are kept strictly apart. A **description** says what a character *is* — its strokes, its junctions, its named parts — and carries no numbers at all. A **genome** is a style file: one file holding every number a style chooses, from stem weight to counter size. A pluggable renderer turns description plus genome into contours, and the compiler turns those into a font. Where a number is not a style choice but a fact about how type is actually drawn, it comes from the **ledger** — a table of measurements taken over a reference population of 72 professional fonts, stored in `observations/` and swappable like any other input.

**Building a font needs no reference font and no network.** Everything the build reads — the 101 characters, the genomes, the ledger — is in this repository. The reference fonts are needed only to re-derive the ledger's numbers or to score a build against the population, and none of them is redistributed here.

**PheneType is not a machine-learning system.** No model is trained and nothing is sampled. Every outline is computed from the character descriptions, the genome and the ledger, and the same inputs always produce the same font, byte for byte. Some AI coding tools were used in developing the project's code, but none are involved in building a font.

**Try it in a browser:** the [playground](https://luminationlabs.github.io/phene-type/) runs this engine on your own machine, with nothing installed — pick a style, move its dials, watch the letters redraw, and download the font.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/figures/pipeline-dark.svg">
  <img alt="The lowercase a and the capital R in five panels: the description&#x27;s YAML with no numbers in it, the resolved skeleton of centrelines and junctions on the metric lines, the stroke edges the genome&#x27;s weights give, the compiled outline&#x27;s on-curve points and handles, and the filled glyph" src="docs/figures/pipeline-light.svg">
</picture>

*From description to font, drawn by the pipeline itself (`tools/readme_figures.py`; genome `neutral-grotesque`, renderer `grotesque`).*

```
 corpus/  (structure, no numbers)        genomes/  (every number a style choice)
        \                                   /
         v                                 v
      RESOLVER  — pure, deterministic; applies a genome to a description
         |  ResolvedGlyph: a typed skeleton in font units
         v
      RENDERER  — a plugin; monoline, grotesque and serif ship
         |  contours
         v
      hygiene  ->  spacing (from the rendered shape)  ->  OTF  ->  evaluation
```

> This tree is the development version **0.2.0.dev0**, unreleased; the last
> release is **0.1.0**, the first public one. Everything this README says
> describes the tree as it stands, not 0.1.0: the slab serif `serif-slab`,
> for one, was a preview in 0.1.0 and ships only from the next release
> ([`CHANGELOG.md`](CHANGELOG.md), "Unreleased", says what has changed since).
> **Apache-2.0** for the engine, **CC BY-SA 4.0 with an output exception** for
> the corpus under `corpus/`; `LICENSING.md` is the path-by-path map. **Fonts
> you build are yours** — neither licence reaches the output.

## Status: what this tree holds (unreleased)

Six genomes ship: four styles and two test variants. Of the styles, three are sans, built by the `grotesque` renderer: `neutral-grotesque`, `humanist` and `demo-contrast`; one is a slab serif, `serif-slab`, built by the `serif` renderer (below). The two test variants of the neutral grotesque, `test-single-storey` and `test-double-storey`, are there to exercise the alternate forms, not offered as styles, and differ from it by one switch only: whether a letter with two forms, such as the a, takes its single-storey or its double-storey form. All of them build complete, kerned fonts for the 101 characters (printable ASCII, the curly quotes and the en and em dashes), and every number in them traces to a measurement or a stated override. They are research-grade, not finished type: some joins, hooks and terminals still show defects at large sizes, and outlines may change in any 0.x release (the API's call signatures are what `docs/API.md` keeps stable). [`CHANGELOG.md`](CHANGELOG.md) says what ships and lists the known issues plainly.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/figures/specimen-dark.svg">
  <img alt="Six specimen blocks, each setting the word Handgloves large, then the pangram &quot;Sphinx of black quartz, judge my vow.&quot;, the capitals A to Z, and the figures 0 to 9 with some punctuation: the genomes neutral-grotesque, humanist, demo-contrast, test-single-storey and test-double-storey drawn by the grotesque renderer, and serif-slab drawn by the serif renderer" src="docs/figures/specimen-light.svg">
</picture>

*The styles this tree builds, each by its own renderer, set from each font's own outlines, advance widths and kerning (`tools/readme_figures.py`).*

## Install

```
git clone https://github.com/luminationlabs/phene-type.git && cd phene-type
python3 -m venv .venv && .venv/bin/pip install -e '.[eval]'   # [eval]: specimens and scoring
```

That install builds and scores fonts; it does not carry the test suite. To run the tests, install the `[dev]` extra as well, as `CONTRIBUTING.md` does: `.venv/bin/pip install -c constraints.txt -e '.[dev,eval]'`, then `.venv/bin/pytest`. `[dev]` brings pytest-xdist, which the suite's default options (`-n auto` in `pyproject.toml`) need.

## Use a style

```python
from phene_type import api

corpus = api.load_corpus()                       # the 101 shipped characters
genome = api.load_genome("neutral-grotesque")    # or a path to your own
result = api.build(corpus, genome, renderer="grotesque")
api.save_font(result.font, "phene_type.otf")

one = api.build(corpus, genome, renderer="grotesque", glyphs=["a"])
print(api.to_svg_path(one.outlines["a"]))        # an SVG path, ready to draw
```

A **dial** is one number in a genome. To turn one, ask the genome what dials it has and make a new genome:

```python
for dial in api.describe_genome(genome):         # path, value, population range
    print(dial.path, dial.value, dial.low, dial.high)

wider = genome.with_params({"counters.area": 1.05})
```

An **axis** is one control that moves several dials together. `contrast` moves the thin/thick ratio, the bar weights and the bowl weight at once; a genome has to declare an axis to use it, and of the shipped styles only `demo-contrast` declares this one. `widths.scale` is available on every genome: it makes every character wider or narrower by scaling the white inside it and keeping the stroke weight.

```python
modulated = api.load_genome("demo-contrast").with_params({"axes.contrast": 0.9})
tenth_wider = genome.with_params({"widths.scale": 1.1})
```

`result` keeps every stage — `.resolved`, `.rendered`, `.outlines`, `.spacing`, `.kerning`, `.diagnostics` — and the same pipeline is on the command line:

```
.venv/bin/phene-type build --genome neutral-grotesque --renderer grotesque  # build/phene-type-<genome>-<renderer>.otf
.venv/bin/phene-type eval  --genome humanist    # scores and specimens in build/eval/<genome>/
```

With no `--renderer`, `build` and `eval` draw a genome with the renderer its own file names (`genome.renderer`): `grotesque` for the sans styles, `serif` for the slab serif.

`eval` prints every check a build fails (the project calls a pass/fail threshold a *gate*) and exits 1 when any does, so a red exit is a report rather than a crash; without the reference fonts in place it says so and skips the two scores that need them.

`docs/API.md` is the contract; `help(phene_type.api)` is the reference.

## The slab serif

`serif-slab` is a slab serif drawn by the `serif` renderer, which draws the grotesque renderer's strokes and adds a serif at every end that calls for one. It reads 0.7830 on the project's serif measure (the median soft IoU of its letters and figures against three slab references), over the bar of 0.75 a serif must reach to ship (`docs/TEST-PLAN.md`); the gaps that still show are listed in [`CHANGELOG.md`](CHANGELOG.md).

```
.venv/bin/phene-type build --genome serif-slab    # drawn by serif, the renderer its file names
```

From Python it is `api.load_genome("serif-slab")`, built with `renderer=genome.renderer`. A second serif style, `serif-transitional`, is a draft in the source tree and is not offered: it needs stroke modulation (thick and thin along a curve), which the renderer does not yet draw.

## Write a character or a renderer

A character description is declarative YAML with no control flow and no magnitudes: topology, roles, metric-relative placement, alternates. **`docs/DESCRIPTION-SPEC.md`** is the schema and the placement frame — start there, and `phene-type validate` checks what you write.

A renderer is one pure function from a resolved skeleton to contours; nothing upstream of it knows which one is running, which is what makes a new drawing style a plug rather than a fork. **`docs/RENDERERS.md`** is the contract, with a worked example the test suite executes.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/figures/styles-dark.svg">
  <img alt="The word Rag in seven styles: the five sans genomes drawn by the grotesque renderer, the slab serif drawn by the serif renderer, and the neutral grotesque drawn by the monoline renderer, each over the centrelines its genome resolves" src="docs/figures/styles-light.svg">
</picture>

*The same three descriptions, R a g, under the six shipped genomes and the three standard renderers.*

A renderer is free to go a long way from that. Four **showcase** renderers ship to show how far: `broadnib` writes the skeleton with a broad pen held at one angle, `handdrawn` redraws it as a marker-pen hand that wobbles differently on every glyph, `inline` engraves a white line down every stroke, and `stencil` cuts every closed counter open. None of them knows which character it is drawing, every build of them is byte-identical, and each is held to the same build-time checks as the standard three: where one needs room the contract does not give by default — ink past the frame, a different number of counters — it declares so on its class and is checked against what it declared. They are not scored against the reference fonts, which they are meant not to resemble. Build one with `phene-type build --renderer handdrawn`; `docs/RENDERERS.md` §8–§11 is how to write another.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/figures/showcase-dark.svg">
  <img alt="Four blocks, each setting the word Handgloves and the pangram &quot;Sphinx of black quartz, judge my vow.&quot; in the neutral grotesque style: drawn by the broadnib renderer with thick and thin pen strokes, by the handdrawn renderer with round wobbling marker strokes, by the inline renderer with a white line down every stroke, and by the stencil renderer with gaps cut through every bowl" src="docs/figures/showcase-light.svg">
</picture>

*One style file, four showcase renderers: the neutral grotesque drawn by `broadnib`, `handdrawn`, `inline` and `stencil` (`tools/readme_figures.py`).*

Two rules hold across both: no per-character special case anywhere — a renderer or resolver that needs one has found a defect in the description language, fixed in the spec first — and stroke style is set per kind of stroke and per tag, never by naming a character.

## Reproduce the numbers

No font binary is committed. What is committed is [`refdata/fonts.yaml`](refdata/fonts.yaml): every reference font a derivation reads, with its family, version, licence, source URL, SHA-256 and the path it goes at.

```
.venv/bin/python tools/fetch_fonts.py            # the open fonts, every digest verified
.venv/bin/python tools/fetch_fonts.py --drop-ins # how to place the two proprietary ones
.venv/bin/phene-type fonts check       # what is in place and what is not
```

With those in place, one command re-derives everything and compares it against what is tracked:

```
.venv/bin/python tools/regenerate_all.py         # the cheap self-consistency stages
.venv/bin/python tools/regenerate_all.py --full  # and the population measurements
.venv/bin/python tools/regenerate_all.py --write # regenerate in place instead of comparing
```

The default run needs no font and no network: it re-resolves the ledger's derived values, regenerates the shipped genomes from their source specs, and checks the builds and the recorded gates. `--full` adds the two stages that measure the reference population. Those compare floats exactly, so measure with the library versions in `constraints.txt` (`.venv/bin/pip install -c constraints.txt -e '.[eval]'`). `tools/README.md` has the stage table and the command each stage is.

## How much geometry is left

The claim is that a character is described by its structure and a small set of measured proportions, not by coordinates. This table is the count behind it, read from the tree:

<!-- numbers: generated by tools/readme_numbers.py, do not edit -->
| Measure | Count |
|---|---|
| Characters | 101 |
| Numeric values in descriptions | 0 |
| Ledger rows (shared by all styles) | 305 (3.0 per character) |
| — Measured from reference fonts | 239 (78%) |
| — Derived from measured rows | 31 (10%) |
| — Manually set | 35 (11%) |
| Named parameters in descriptions | 275 |
| — Shared by two or more characters | 5 |
| Style-file values (`neutral-grotesque`) | 260 |
<!-- numbers: end -->

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/figures/provenance-dark.svg">
  <img alt="The lowercase a with three dimensions: its x-height of 518 and its stem of 85, genome values each generated from a population mean, and its aperture floor of 375.6, a ledger row&#x27;s measured mean plus the genome&#x27;s tunable delta" src="docs/figures/provenance-light.svg">
</picture>

*Where a number comes from: every dimension is a genome value or a ledger row, and the figure reads each one through the engine.*

The ledger's rows are shared by every style, and a style file adds its own: its metrics, weights, widths and spacing, and how far it moves each named parameter from the measured value. A manually set row is a number someone chose until the shape looked right: geometry at one remove. A named parameter is a point a description leaves open for a number to fill; one that only a single character uses is closer to a named coordinate than to a relation between letters. The aim is for both to fall, each replaced by a structural statement in a description or by a proportion several characters share. `python tools/readme_numbers.py` rewrites the table; [`docs/STATUS.md`](docs/STATUS.md) has the fuller readings.

## Layout

- `corpus/` — the character descriptions (declarative YAML, no numbers)
- `genomes/shipped/` — the style files; all style lives here; stroke style is set per kind of stroke (stem, bowl, bar…)
- `observations/` — the ledger: population measurements, swappable
- `src/phene_type/api.py` — the public API; everything else is internal
- `src/phene_type/` — schema → resolver → renderers → hygiene → spacing → OTF
- `site/` — the web playground: a static page that runs the engine in the browser (`python tools/build_site.py` assembles it in `build/site/`)
- `tools/` — the measurement probes and the derivation runners (`tools/README.md` is the index)
- `refdata/` — `fonts.yaml` and the derived population tables; no font binary
- `tests/` — the falsification and acceptance suite
- `docs/` — the reference documentation; `docs/STATUS.md` lists it in reading order and `CONTRIBUTING.md` is how to send a change
- `build/` — output (gitignored): fonts, reports, specimen sheets

## Prior work

PheneType comes out of a long line of work on describing letters by structure and parameters rather than as fixed outlines, and owes most of its ideas to it. Hershey's vector alphabets drew letters as centreline strokes [1]. Mergler and Vargo's ITSYLF let a designer synthesize letters by adjusting numeric parameters [2], and Coueignoux generated roman letters from a small set of structural primitives [3]. Knuth's METAFONT made the parametric "meta-font" a working system [4]. Hofstadter's reply argued that no single set of parameters captures what a letter is [5], and his and McGraw's Letter Spirit treated letters as roles such as stem and bowl filled under norms [6]; PheneType's named parts owe much to that idea. Later systems generated fonts from shared rules and per-font parameters [7], built letters from constrained features [8] or parameterizable shape components [9], or interpolated between drawn masters, as Multiple Master and today's variable fonts do [10]. Learned models generate fonts from a manifold of outlines [11], separate structure from style [12], or recover stroke structure from existing fonts [13].

Where PheneType differs is mainly in where the numbers live. Its descriptions are data, not programs, and hold no numbers at all. Every number is either a style choice in a genome or a measurement in the ledger, taken over a reference population and checked against it. The ingredients are not new, and we have not done a systematic literature review, so we make no claim to be first.

1. A. V. Hershey, *Calligraphy for Computers*, NWL Report 2101, U.S. Naval Weapons Laboratory, 1967. <https://apps.dtic.mil/sti/pdfs/AD0662398.pdf>
2. H. W. Mergler, P. M. Vargo, "One Approach to Computer Assisted Letter Design," *Journal of Typographic Research* 2(4), 1968.
   <https://journals.uc.edu/index.php/vl/article/view/5032>
3. P. J.-M. Coueignoux, *Generation of Roman Printed Fonts*, PhD thesis, MIT,
   1975. <https://hdl.handle.net/1721.1/27408>
4. D. E. Knuth, "The Concept of a Meta-Font," *Visible Language* 16(1), 1982.
   <https://journals.uc.edu/index.php/vl/article/view/5329>
5. D. R. Hofstadter, "Metafont, Metamathematics, and Metaphysics," *Visible Language* 16(4), 1982.
   <https://journals.uc.edu/index.php/vl/article/view/5350>
6. D. R. Hofstadter, G. McGraw, "Letter Spirit: An Emergent Model of the Perception and Creation of Alphabetic Style," CRCC Technical Report 68, Indiana University, 1993.
7. B. P. Bauermeister et al., "Method and system for creating, specifying, and generating parametric fonts," US Patent 5,586,241, 1996.
   <https://patents.google.com/patent/US5586241A/en>
8. A. Shamir, A. Rappoport, "Feature-Based Design of Fonts Using Constraints," EP/RIDT '98, LNCS 1375, 1998.
   <https://doi.org/10.1007/BFb0053265>
9. C. Hu, R. D. Hersch, "Parameterizable Fonts Based on Shape Components," *IEEE Computer Graphics and Applications* 21(3), 2001.
   <https://doi.org/10.1109/38.920629>
10. Adobe Multiple Master (1991–92); OpenType Font Variations (2016).
    <https://learn.microsoft.com/typography/opentype/spec/otvaroverview>
11. N. D. F. Campbell, J. Kautz, "Learning a Manifold of Fonts," *ACM Transactions on Graphics* 33(4), 2014.
    <https://doi.org/10.1145/2601097.2601212>
12. N. Srivatsan et al., "A Deep Factorization of Style and Structure in Fonts," EMNLP 2019. <https://doi.org/10.18653/v1/D19-1225>
13. D. Berio et al., "StrokeStyles: Stroke-Based Segmentation and Stylization of Fonts," *ACM Transactions on Graphics* 41(3), 2022.
    <https://doi.org/10.1145/3505246>
