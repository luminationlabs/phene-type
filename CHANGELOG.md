# Changelog

## Unreleased

- **Showcase renderers.** A renderer may set `tier = "showcase"`: one whose purpose is to look unlike the reference fonts. It is held to every check a build runs, against what it declares, and is not scored against the reference fonts — `api.evaluate` raises and `phene-type eval --renderer <it>` exits saying why and which checks still hold. `api.renderers.describe(...)` reports a renderer's name, tier and relaxations, `api.renderers.showcase()` lists the showcase renderers, and `BuildResult.renderer_tier` records the tier. None ships yet. No glyph moved.
- **A renderer may change a letter's counters if it says how many it drew.** A renderer that declares `Relaxations(topology="declared")` sets `closed_counters` on every glyph it returns, and the counter check compares the drawn outline with that number instead of the description's: an inline, a stencil or a filled counter can now build, and is still caught when the number is wrong. Under the default, `"preserved"`, setting the number is an error, and leaving it out under `"declared"` is too. `RenderedGlyph` gains `closed_counters` as its last field and `hygiene.clean` passes a `closed_counters=` through to its check. No glyph moved.
- **Every build checks that a renderer's ink stays near its glyph.** Each glyph's cleaned outline must lie inside its frame box and centrelines grown by one stem width; a renderer that draws further raises `FrameError` naming the glyph, the side and the overflow. A renderer that needs more room says so on its class, `relaxes = api.renderers.Relaxations(ink_reach=…)`, and is held to that. The check is on for every renderer, registered or handed over. The shipped renderers reach at most 0.93 stem widths past the box and declare nothing; no glyph moved. New public names: `api.renderers.Relaxations`, `api.ContractError`, `api.FrameError`.
- **The README counts the numbers that are left.** A new section, "How much geometry is left", shows how many numbers the descriptions hold (none), how many ledger rows are measured, computed or set by hand, how many freedoms the descriptions leave open and how few are shared between characters, and how many numbers one style file sets. `tools/readme_numbers.py` writes the table from the tree and a test fails when it goes stale.
- **Kerning strength is re-fitted to the current reference set.** The share of a pair's excess gap that a kern takes back was fitted on the first three reference faces and never redone when the reference set grew to four designs. Re-derived on those four it is 0.276, down from 0.312, so every kern is about a tenth weaker. On the neutral grotesque the kerned `To` now sits at the same gap as the grotesque reference's. No outline moved.
- **A T no longer crowds an h, an l or an i.** The kerning measured how far apart two letters sit only between the baseline and the x-height, so it could not see a T's bar meet an h's ascender above that, and it pulled `Th`, `Tl`, `Tb`, `Tk` and `Ti` as tight as `To`: on `neutral-grotesque` the bar ended about a third of the designed space from the ascender. The gap is now measured over the full height both letters draw, and a pair that already meets at its designed space there is left alone, as every reference face leaves it. The same goes for `Vh`, `Yl`, `Wb`, `Fh`, `fT`, `lT`, `dT` and the like; `To`, `Ta`, `AV` and the other pairs that meet low keep their kerns, and `Tf` keeps a smaller one. No glyph moved and no advance changed: only the kerning did, on every style. `tools/calibrate_kerning.py` reads the same gap, runs again (an option name had been misspelt), and can re-read the reference faces the kerning strength was measured on (`--faces`); on the new gap it reads that strength as 0.320 against the 0.312 shipped, which is left in place for now (`spacing/kerning.py` says why).
- **Drawing with the width changed is fast again.** With `widths.scale` away from 1, every build first reads the whole character set to count the strokes each width holds. The web playground draws a line one glyph at a time, so it paid that once per glyph: about 30 glyphs took most of a minute in the browser. The counts are now kept per style and reused, including when only the width moves. No glyph moved.
- **The r keeps its arm at narrow widths.** With `widths.scale` at about 0.75 or less the r's arm collapsed into a slanted spike. The arm's crown is placed as a share of the width and its end half a stroke in from the right edge, so on a narrow r the crown reached and then passed the end, and the curve between them had nowhere to go. The crown now always stops just short of the end, and a curve's point that is above both its neighbours is treated as its top however narrow the letter. No shipped glyph moved.
- **The f's hook runs level to its end.** The hook now ends on the right edge level with the hook's own crown, so the hook runs nearly level to a square cut, as the reference faces' f does. Before, the end was placed by a hand-set number well below the top, so the hook curled down and met the cut with a step on its inner edge. A `level()` placement now also follows its target when the ink pass moves it. Only the f moved, in every style; the ledger lost the row that placed the old end and the row it aimed at (299 rows to 297).
- **The f and the r take their widths from the reference faces.** A new probe, `tools/measure_lc_width.py`, measures the f's and the r's ink width over the x-height across the 72 reference faces (the same measurement the capitals' widths already use), and the genomes now derive the f's width from it instead of holding a hand-set value. The grotesque-class styles barely change (0.2762 to 0.2802 em, f and r together). The humanist's f widens from 0.2684 to 0.3451 em, its class's width, and its r now takes a width of its own, 0.2853 em, because the humanist class draws the r much narrower than the f. Only the f and the r moved, in every style; the population evidence gained two rows (1,096 to 1,098).
- **`widths.scale` keeps the strokes and scales the white.** A width is now drawn `k × stem + scale × (width − k × stem)`, where `k` is how many strokes a horizontal cut crosses in the glyphs that share it, so a narrower or wider font keeps its stem weight and only its counters and spaces change, as a family's condensed and wide members do. Before, the scale multiplied the whole width, so at 0.7 an n's counter shrank to half. `genome.widths` now always holds the widths the genome states; the build applies the scale. Nothing moves at the default scale of 1.0.
- **The k's arm reaches as far as its leg.** The arm now ends one step inboard of the right edge at the x-height, as the capital K's arm does, and its angle is whatever the joint and the width make it. Before, it was drawn at a fixed angle and stopped well short of the leg (its reach was about 0.77 of the leg's; the reference faces hold it near 0.95 at every width, while their arm angle changes with the width). Only the k moved, in every style.
- **The j's tail ends level with its own bottom.** The tail's end now stands on the left limit at the height of the tail's lowest point, so the curve runs out level to it. Before, the end sat at a height of its own and was built as the curve's side extreme, which pulled it half a stroke inboard; the last quarter of the curve came out narrower than half the stroke, and its inner edge folded into a small slot. Only the j moved, in every style; the ledger lost the row that placed the old end height (300 rows to 299).
- **The i, the l and the narrow marks follow the stem weight.** A width that is a multiple of the stem is stated as one, stays one when the stem moves, and is not a width `widths.scale` scales. Eight bodies on every genome — the i (and the l, which is like it), the j, the period and colon, the apostrophe, the closing quotes and the grave — are the stem's own multiples, but were written into the genomes as plain ems, so turning `weights.stem` up left them at the old weight (at x1.4 on `neutral-grotesque` the n's stems were 119 units and the i's and l's 100) and `widths.scale` 0.7 narrowed the i's body below its own stem. A genome file may now state a width as `stems(<k>)`; `tools/generate_genomes.py` writes that form for every width it derives from the stem, `with_params` re-derives it when the stem moves, `widths.scale` leaves it alone, and setting it by hand makes it an ordinary width again. `describe_genome` reports it with `kind="stems"`. At the shipped settings no glyph moved (`tools/f7_report.py --drafts`). The straight double quote stays in ems: it is derived from the apostrophe's rounded width, and carrying the multiple through would move it by 0.0001 em.

- **The double-storey a's foot spur stands on the baseline.** The spur now leaves the foot of the stem as a corner, the way L's arm leaves its stem, so its lower edge sits on the baseline with the stem's end at every weight. Before, it started part-way up the stem at a fixed height, so at heavy weights its lower edge dipped below the stem's foot and at light weights it floated above it. Only the a moved, and only in the four styles that draw the double-storey a; the ledger lost the two rows that placed and measured the old spur height (302 rows to 300).
- **Builds are about 40% faster, and no glyph moved.** The counter check that closes every build counted enclosed regions with a cell-by-cell flood fill in Python; it now labels connected components by horizontal runs (`evaluate.raster.label_components`), which gives the same answer. A full build of `neutral-grotesque` with the `grotesque` renderer went from 6.9 s to 4.0 s on one machine, and `tools/f7_report.py --drafts` reports no charstring moved.
- **A web playground.** `site/` is a static page that runs the engine in the browser: pick a style, move its dials, watch the specimen redraw, and download the font. `python tools/build_site.py` assembles it in `build/site/`. `.github/workflows/pages.yml` publishes it with GitHub Pages on every push to `main`. The browser has no skia-pathops, so `site/py/pathops/` stands in for it: a Python translation of the parts the engine uses, with the path operations themselves done by Skia's WebAssembly build, and `tests/test_site.py` holds its outlines to real skia-pathops.

## 0.1.0 — first public release

PheneType builds real OpenType fonts from two separate inputs: descriptions of what each character is (its strokes, joins and named parts, with no numbers in them), and a **genome**, one style file holding every number a style chooses. Numbers that are facts about how type is drawn come from the **ledger**, a table of measurements taken over 72 professional fonts.

### What ships

- **101 characters**: printable ASCII plus the curly quotes and the en and em dashes, described once and drawn by every style.
- **Five sans styles**, all drawn by the `grotesque` renderer:
  - `neutral-grotesque` — a plain grotesque sans, every value read from the measured grotesque fonts.
  - `humanist` — a humanist sans: more open, with a double-storey g and a tailed l.
  - `demo-contrast` — the neutral grotesque with one knob turned (`contrast` at 0.8), to show one number moving several related values at once.
  - `test-single-storey` and `test-double-storey` — the neutral grotesque with single-storey or double-storey a and g, which exercise the alternate-form machinery.
- **Three renderers**: `grotesque` (filled sans outlines), `serif` (the grotesque body plus slab serifs and ball terminals) and `monoline` (an even-weight centreline drawing, a check on the skeletons rather than a finished style).
- **One preview, `serif-slab`**: a slab serif drawn by the `serif` renderer. It is installed but not shipped — not signed off and not held to the shipped gates — and is built with `phene-type build --preview serif-slab` or `api.load_genome("serif-slab", preview=True)`. Its font is named `PheneType serif-slab Preview`.
- **A Python API** (`phene_type.api`, documented in `docs/API.md`) and a `phene-type` command line: build, validate, evaluate, inspect and turn a genome's dials.

Builds are byte-identical across macOS and Linux. Building a font needs no reference font and no network. The reference fonts are needed only to re-derive the ledger or to score a build against them, and none is redistributed.

### Shapes measured and redrawn before release (2026-11-23 to 2026-11-27)

Each of these was measured on the 72 reference fonts first and then drawn to the measurement:

- **b, d, p, q, g and a: how a bowl joins its stem.** The bowl now crosses the stem's edge about a quarter of the x-height up, steeply and thinned, so the stem's end stands past the join as a short spur and the counter meets the stem smoothly, as in the measured fonts; before, the bowl ran along the stem and left a stub and small steps at the stem's ends.
- **Small steps where strokes join** are filled (the a's foot, the y where its diagonal turns into its tail, barbs inside d, p and the `@`'s a).
- **B** draws one waist bar where its two bowls meet, not two stacked.
- **S, s and `$`** carry a full stem through the spine and have bowls as full as the measured fonts'; the S no longer reads as a Z.
- **6 and 9** stand upright as long as the measured figures do before turning, and their head and tail end where the measured ones end.
- **2**'s head flows into its diagonal.
- **The double-storey g**'s loop starts above the baseline, so its link spans the measured gap.
- **The double-storey a**'s hook rises out of its stem at the stem's weight, and its tip is placed where its ink ends.
- **Slab preview widths:** E, F and every figure take their own measured widths (they had shared one held by hand), and D, K and N their class's; serif brackets meet their strokes at the measured slope, and lowercase head serifs are as deep as the head's own slab.

### Known issues

**Slab-serif preview** — it scores 0.69 on the project's serif measure against a bar of 0.75; the bar has not been lowered to ship it. What still shows:

- small notches and steps where strokes join at k, K and x (shared with the sans styles, below);
- `%`, `&`, `@` and `#` are heavy for the face, and the `@`'s inner a is boxy;
- c and s end in flat cuts where slab fonts usually end in a ball or a bulb (a, r, f and c's top draw balls);
- round dots are drawn inside a box sized for square dots, so they read small;
- the G's lower curve runs flat into the foot of its upright, with a small notch in the inner corner;
- the semicolon's comma has a small notch;
- its bowl joins (b d p q g) sit low, where the measured serif fonts join them, so the crotch between bowl and stem is small;
- the second serif draft, `serif-transitional`, is not offered: among other things it has no stroke modulation (thick-thin variation along a curve), which a transitional face needs.

**Sans styles**

- The f's top hook is short and ends with a small tick on its inside.
- Small notches at the joins of k, K and x, and slightly notched crotches in R, K and Q, on every style: the corner-rounding radius at a join has not been measured yet.
- G shows a thin sliver where its curve folds into the foot of its upright.
- On `demo-contrast` (contrast turned up), the double-storey a's bowl meets its stem low (its crotch at under half a stem, where the measured grotesques stand at about 0.7), the d's counter comes to a slight point at the stem, and the 2 has a small knob at its bottom left.
- The double-storey g's neck (the link between its bowl and loop) is drawn at full stroke weight where the measured fonts thin it.
- The y's tail, the J's hook and the e's terminal are queued for a closer look against the measured fonts.
- The humanist a's hook is cut almost horizontally where humanist fonts cut it square to the stroke.
- `contrast` shows mainly on round letters (o, e, c, the bowls) and in the bars, and no longer changes the slope of the S's spine. The S, s and `$` carry a full stem through the spine on every style and thin only at the top and bottom curves, as the measured fonts do; at high contrast the spine is still one even weight rather than swelling, since the `grotesque` renderer has no stroke modulation.
- The 5's lower tail ends further right than the measured fonts end it.
- On the humanist, kerning has to open a few capital pairs to stop them touching: LJ (+19 units), YY (+7), TY and YT (+2).

**Evaluation**

- The serif score barely separates a sans from a slab: against the slab reference fonts the plain neutral grotesque scores 0.62 (median over all glyphs) to the slab preview's 0.68, and glyph by glyph the slab is no better than the same genome drawn without serifs at the median.
- The renderer-free check of a serif draft reads the skeleton's widths against measurements of drawn ink, which includes the slabs, so it scores the drafts lower than their drawn widths deserve.
