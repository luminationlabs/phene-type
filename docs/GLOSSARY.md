# Glossary

Every closed vocabulary the description language uses, with the industry term where one exists. Each section is one table; the spec that owns each set is named in its heading.

Where a word is ours by necessity, the nearest trade concept is given instead. Where the trade's word and ours differ, the difference is the point and is stated.

## Anatomy roles — the closed 13 (`ROLES`, DESCRIPTION-SPEC §3.2)

All thirteen are the trade's own words in the trade's own sense.

| role | the trade |
|---|---|
| `arm` | a horizontal stroke not connected to a stem at one or both ends (E, T) |
| `bowl` | a closed curved stroke enclosing a counter (b d o p q D O P Q) |
| `crossbar` | the trade splits this three ways: **bar** (A H R e f), **crossbar** (the middle stroke of A and H), **cross stroke** (the stroke through f and t). One role covers all three |
| `ear` | the finishing stroke on the upper right of a lowercase g's bowl. (r's is a *terminal*, not an ear) |
| `leg` | the down-sloping stroke of K k R |
| `link` | the connecting stroke between bowl and loop in a double-storey g. Synonyms: *neck*, *collar* |
| `loop` | the enclosed counter below the baseline in a double-storey g |
| `shoulder` | the curved stroke projecting from a stem in h m n. Wikipedia prefers *arch* for h m n and keeps *shoulder* for R |
| `spine` | the main curved stroke of S s |
| `spur` | a small projection off a main stroke, where a curve meets a straight stem (G, e) |
| `stem` | any vertical stroke. (*shaft* is not a trade word) |
| `tail` | the descender of Q, or the short diagonal of R |
| `tittle` | the dot on i and j. *dot* is equally standard |

Standard role words the set deliberately omits, and where they live instead: *counter* and *aperture* (counter `type:`), *serif*, *terminal*, *finial*, *beak* (terminal styles — `finial` and `beak` are not expressible), *apex* and *vertex* (junction kinds), *bar* and *cross stroke* (edge ids), *arch* (edge `form:`), *lobe*, *hairline*, *swash*, *instroke* / *outstroke* (nothing draws them).

## Junction kinds — the closed 8 (`JUNCTION_KINDS`)

The taxonomy is ours: no glossary enumerates meetings by degree.

| kind | degree | the trade |
|---|---|---|
| `apex` | 2 | standard; two strokes meeting **above** (A M X). Never used of a bottom meeting |
| `vertex` | 2 | standard; two strokes meeting **below** (V W v w) |
| `branch` | 3 | the trade's verb: a stroke *branches* from a stem; the site is the **joint** |
| `joint` | 2 | standard for an angle of *strokes*. (The trade reserves *corner* for angles of white space, as in W) |
| `tangent` | 2 | ours. Curve geometry, not anatomy — but it is the accurate word for a smooth (G1) meeting, and no anatomy word separates smooth from angled |
| `tee` | 3 | ours. A stroke *ending* on another, which the resolver and the serif device treat differently from two strokes meeting at an angle |
| `cross` | 4 | ours. The trade names the event (*cross stroke*) and no meeting kind |
| *`confluence`* | 3+ | **retired.** The five nodes that carried it are `branch`, and each member says how it seats (`meets: seat:`) |

Related registry keys: `$junction.ink_trap` (standard — *ink trap*, negative space opened at a stroke intersection), `$junction.taper`, `$junction.taper_extent` (standard-adjacent — the trade tapers a stroke *end*, not a joint), `$junction.limb_gap` (ours: how far along a host member an `along`-seated limb roots, in stem widths), `$junction.bowl_limb_gap` (ours: the same for a limb leaving a bowl along its return, the R's leg, bound to its own row). `meets: seat: inside` with `share:` (ordinary words: a stroke leaving a dot from inside it, at a share of the dot's width, its outer edge on the dot's edge; DESCRIPTION-SPEC §3.3).

## Terminal styles — the closed 7 (`TERMINAL_STYLES`)

The trade's umbrella for both seriffed and unseriffed endings is **stroke ending**; its *terminal* excludes serifs. Ours is the umbrella.

| style | the trade |
|---|---|
| `ball` | standard — a terminal resolving into a circle |
| `teardrop` | standard — a terminal resolving into a teardrop. Synonym: *lachrymal* |
| `flared` | standard, among the attested terminal modifiers |
| `rounded` | standard |
| `pointed` | the attested modifier is **acute**; *pointed terminal* circulates without a citable definition |
| `sheared` | standard — chopped on a plane. (*cut* is unusable: a **cut** of a face means a design) |
| `serif` | the trade forbids this by definition — a stroke ending in a serif is not a *terminal*. The enum has to name the seriffed ending somehow |

Not expressible: `finial` and `beak`, both attested terminal kinds. `$terminal.shear_reference` takes `auto` / `perpendicular` / `horizontal` / `vertical`.

## Edge forms — the closed 5 (`FORMS`)

| form | the trade |
|---|---|
| `arc` | standard — any curved contour |
| `arch` | standard — the arching stroke of h m n (Wikipedia's precise alternative to *shoulder*) |
| `line` | ours; nearest is *straight stroke*. Pure geometry |
| `ring` | standard as a closed contour with no endpoints. (`loop` is the g role alone) |
| `s_curve` | the trade writes *S-curve*; the anatomical name for the s's own is the **spine**, already a role |

`ends: circular` on an `s_curve` (DESCRIPTION-SPEC §3.2): ordinary words, the spans to the curve's free ends drawn as circular arcs rather than at the role's fullness. The trade has no separate word for it.

## Counters

| term | the trade |
|---|---|
| `counter` | standard — the negative space enclosed by a letterform |
| `type: closed` | standard — fully enclosed (o, d) |
| `type: open` | standard — partly enclosed (c, u) |
| `type: aperture` | standard-adjacent — *aperture* names how open the mouth of a partly-enclosed counter is (n C S) |
| id `eye` | standard, and **e's alone** — the enclosed space of a lowercase e. A B P R g 4 8 take `counter` |
| id `aperture` | the opening of a partly-closed bowl (6, 9) |
| id `belly` | ours; nearest *lower bowl* |
| key `throat` | ours; the aperture's narrowest point. Shop talk, no headword |
| ids `inner` `upper` `lower` `left` `right` `c1` `c3` `tail` | positional, not anatomy |

## Placement heads (DESCRIPTION-SPEC §2)

All ours: a declarative letterform grammar has no trade counterpart. The nearest trade concept for the family is *the sentences a type designer writes in a spec*.

| head | what it says |
|---|---|
| `centre` | the middle of the frame axis, said structurally rather than as 0.5 |
| `on(<edge>)` | this coordinate is wherever that edge is — a single-axis derivation |
| `solve` | fully determined by the declared constraints |
| `level(<node>)` | the same height as that node |
| `along(<edge>)` | an endpoint on its own edge's carrier |
| `above(x)` / `below(x)` / `beside(x)` / `inboard(left\|right)` | one lattice step from a named line or side |
| `partway(<edge>, <waypoint>, dof(x))` | a share of the clear width between an edge and a waypoint, the share a freedom |
| `{ref:, times:}` | a scaled metric reference |
| `mirror(<node>)` | the image of that node under the declared symmetry |
| `offset(<value>, toward:)` | a displacement from the symmetry axis |
| `ink(<value>)` / `axis(<value>)` | the two domain heads: which reading of the frame the value is stated in |
| `ink_inset(<limit>, <ref>)` | an inset from the ink boundary — the spur-reach mechanism; through a freedom, the s's upper terminal and the k's and K's arm |
| `band(<host>, inset:)` | the attachment band on a host member |
| `{derive: aperture}` | the resolver derives this from the counter's opening |
| `dof(<name>)` | **the one citation form**: this is a declared freedom, and `observations/bindings.yaml` says which ledger row answers it |
| `$role.param` | a registry parameter |
| *landmark name* | a glyph-local named coordinate |

`reflected(<value>, about: <c>)` is a **derived spelling**, written only by the `symmetry:` and `construction:` generators and refused at the corpus surface.

The four frame words `left` `right` `top` `bottom` are the ink domain's sugar (`left` *is* `ink(left)`); `centre` is the axis domain's. `ink` and `axis` are reserved names a landmark may not take. The metric lines are separate and all standard: `baseline`, `x_height`, `cap_height`, `ascender`, `descender`, `overshoot`, `upm` (*units per em*). The trade's collective noun for that last group is **vertical metrics**.

A **limb** is a subordinate straight member springing from a stem (K's and k's arm and leg, R's leg, M's diagonals). The trade names the individual strokes and has no collective noun; `$junction.limb_gap` needs one.

## Ledger row kinds and verdicts (DESCRIPTION-SPEC §6)

Ours by necessity: this is experimental-design vocabulary, not typography.

| term | what it is |
|---|---|
| row kind `universal` | a reading that holds across the whole population |
| row kind `norm` | a class-indexed reading: one value per style class |
| row kind `control` | a reading taken to check a method, not to be cited by a description |
| row kind `neutral` | the population's central value for a style parameter |
| row kind `seed` | a placeholder awaiting a probe; it states the question, not an answer |
| *retired kinds* | `sample` and `fact3` — a handful of faces is a sample, not a population |
| verdict `INVARIANT` | the population agrees closely enough that the value is structural |
| verdict `BANDED` | the population spreads over a range, and the range is the claim |
| verdict `FREE` | the population does not constrain it; style decides |
| binding keys | `from:` `seed:` `control:` `measured:` `by: class` `claim:` `shared_by:` `row()` — how `observations/bindings.yaml` answers a `dof()` |
| claim heads | `universal()` `norm()` `free()` `sample()` `provisional()` `default()` `observed()` `control()` `seed()` — the binding table's claim vocabulary. Only `universal()` also appears in the corpus, in `asserts:` |
| `envelope` | the population range a style value is judged against (`observations/envelopes.yaml`) |

## The project's own nouns

| term | what it is | nearest outside the project |
|---|---|---|
| **genome** | the file holding every number of one style | a **designspace** or a **master**; the trade's name for the whole idea is a **parametric font** |
| **ledger** | `observations/observed.yaml`, the measurement table | none |
| base genome | `genomes/base.yaml`: the value every style inherits for every registry name. Declares no renderer and builds no font | a default master |
| renderer | the plugin turning a skeleton into ink | none; nearest is an instance generator |
| skeleton | the resolved centreline structure | standard-adjacent; the trade's own word. Cf. **monolinear** |
| population | the 72 faces every ledger row is measured over (BOUNDARIES §1) | none |
| weight instance | another weight of a population face whose download is a variable master, pinned at another point of its weight axis (`refdata/fonts.yaml`'s `weight-instance` role); outside the population | standard — a variable font's **named instance** or **static instance** |
| device, port, weld, share | cross-glyph structure sharing | **components** and **composite glyphs** |
| frame, frame token | the normalised description space | the **body**, and the **em square** |
| sidebearing | the space beside a glyph's outline | the OpenType spec writes **left side bearing**, two words |
| advance | the pen movement after a glyph | standard — *advance width* |
| PheneType | the project | *phenotype*, by intention |

## Styles, scores and checks

Words the README, the command line and the playground use for turning a style and for judging a build. None is coined: each is an ordinary word given one fixed sense here.

| term | what it is | nearest outside the project |
|---|---|---|
| dial | one number in a genome, such as the stem weight or the x-height; `api.describe_genome` lists them with their population range, and the playground draws each as a slider | a parameter of a parametric font; an **axis** in a variable font, when it is one number |
| axis | one control that moves several dials together, declared by the genome that uses it (`contrast` moves the thin/thick ratio, the bar weights and the bowl weight at once) | a variable font's **axis**, which likewise drives several masters' values at once |
| tunable | a dial on a named parameter of the descriptions: the genome states how far it moves that parameter from the ledger's measured value (a delta), not the value itself; the genome's `tunables:` block | none; a per-style adjustment of a measured default |
| inside corner radius | how round the white corner is where a stroke ends on another stroke's side (the H's bar, the n's arch leaving its stem, the K's crotch), in stems: the radius of the circular arc the renderer draws there. A genome states it as `renderer_params.<renderer>.fillet`; one that states none takes its class's measured value, 0, a sharp corner (decision 2026-12-13); the playground draws it as the slider "Inside corner radius" | a **fillet**, or a rounded **crotch**; its opposite, a notch cut into the corner, is an **ink trap** |
| gate | a pass/fail threshold a build is checked against; `phene-type eval` prints every gate a build fails and exits 1 when any does | an acceptance criterion, a test threshold |
| tier 1 | the score of a style before any renderer draws it: the resolved skeleton's proportions read against the population's measured rows, as a share of measures inside the population's range (the skeleton report `phene-type eval` writes) | none |
| tier 2 | the score of one style drawn by one renderer: each glyph's ink, rasterised at a matched x-height, against the population's consensus map, the share of the reference fonts that ink each pixel (the envelope report `phene-type eval` writes) | none; a population-relative shape score |
| soft IoU | the overlap of two grey rasters: the sum over pixels of the smaller value divided by the sum of the larger. On black-and-white rasters it is the ordinary intersection over union; 1 is identical, 0 shares no ink. Tier 2 and the shape score against the references read it | **intersection over union** (the Jaccard index), on greyscale |
| standard renderer | a renderer that draws a style the way type is drawn and is scored against the reference fonts: `grotesque`, `serif` and `monoline` | none |
| showcase renderer | a renderer that draws any style in a deliberately unconventional hand (`broadnib`, `handdrawn`, `inline`, `stencil`); held to the same build checks as a standard one, never scored against the reference fonts, which it is meant not to resemble (`docs/RENDERERS.md` §8) | a display or effect treatment of a typeface |
