# Writing a renderer

A renderer is the one place in phene-type where *style of execution* lives: it turns a fully resolved skeleton into contours. Everything upstream — the description, the observations, the genome — is renderer-blind, which is what makes "the same character, drawn a different way" a plug rather than a fork.

This page is the third-party contract. It is deliberately short and it is **executable**: the worked example below is run as a test (`tests/test_api_renderer.py`), so it cannot rot. The normative design statements it points at are `docs/ARCHITECTURE.md` §7 (the plugin API) and §10 (edge profiles); the API it uses is `docs/API.md`.

## 1. The contract

```python
class Renderer(ABC):
    name: ClassVar[str] = ""
    relaxes: ClassVar[Relaxations] = Relaxations()   # nothing relaxed
    tier: ClassVar[str] = "standard"                 # or "showcase"
    def render(self, glyph: ResolvedGlyph) -> RenderedGlyph: ...
```

One method. Everything else is an obligation on what comes out of it, and the build checks the ones it can on every glyph of every renderer — registered or handed over. A renderer that needs room states it in `relaxes` and is then held to what it declared (§8). Of the three standard renderers, `grotesque` and `monoline` relax nothing and `serif` declares `ink_reach=0.1`, because it holds a slab's reach at the style's own weight (its rule 10) and a lighter stem leaves the slab standing past the one drawn stem; of the four showcase renderers (§11), `inline` and `stencil` declare `topology="declared"`, `handdrawn` declares `ink_reach=0.05`, and `broadnib` declares nothing.

1. **Pure and deterministic.** No file access, no clock, no randomness, no global state, no genome — and no `set` iteration reaching an output. Same `ResolvedGlyph` in, same contours out, byte for byte, in any process. Irregularity is allowed when it is drawn from the glyph's own geometry (§9).
2. **Closed cubic contours.** Every contour's last segment ends where its first segment starts, and consecutive segments share endpoints exactly. Straight runs are still cubics; the compiler recognises them and writes `lineTo`.
3. **Overlap freely.** `phene_type.hygiene` unions your contours before anything else sees them, so stamping overlapping pieces is not just allowed, it is the easy way to write a renderer. Contour *direction* is not yet required to mean anything — hygiene normalises it.
4. **Never fail on a valid corpus character, and never carry a per-character special case.** A character that needs one is a defect in the description language, to be filed against `docs/DESCRIPTION-SPEC.md` and fixed there. This rule is the project's spine; a renderer that breaks it has stopped being a renderer.
5. **Return an edge profile.** `RenderedGlyph.profiles` is what the spacing engine spaces from. Call `api.renderers.edge_profile(contours, glyph)` — the exact ARCHITECTURE §10 computation every shipped renderer uses. Do not re-implement it.
6. **`advance` is the provisional *body* advance**, not a final width: state the body and say nothing about sidebearings, because the spacing engine replaces it from the profiles.
7. **A terminal style you do not implement raises `UnsupportedTerminal`.** ARCHITECTURE §5.2 reserves `ball`, `teardrop`, `serif` and `flared`: they parse and validate, and a renderer that cannot draw one must say so rather than draw something else.

Coordinates are font units, y = 0 on the baseline, x = 0 at the left body edge; angles are degrees counter-clockwise from +x.

## 2. What you are given

`ResolvedGlyph` — every number in it is concrete font units, the genome already applied:

| field | what it carries |
|---|---|
| `name`, `codepoint` | the glyph's identity |
| `frame` | `upm`, `baseline`, `x_height`, `cap_height`, `ascender`, `descender`, `overshoot`, `body_left`, `body_right` |
| `segments` | the centerlines: each has `id`, `parent_edge`, `role`, `form`, `centerline` (a tuple of cubics), `start`/`end` node ids, a `style` mapping and an optional `taper` |
| `junctions` | where strokes meet: `kind` (apex, branch, cross, joint, tangent, tee, vertex), `position`, the `members` with their tangents and each member's `stop` |
| `terminals` | free stroke ends: `style`, and for a `cut` terminal the resolved `shear_reference` and `shear_angle_deg` |
| `counters` | declared counters and their type (`closed`, `open`, `aperture`) |
| `style` | `stem_width`, `contrast`, the per-role `params`, `counters`, and `renderer_params` — the one renderer-aware field, keyed to **your** `name` in the genome |

You are not obliged to use all of it. The example below uses `segments`, `frame` and `style.stem_width` and nothing else, and it draws the whole 100-character corpus.

## 3. Three ways to be reachable

| door | how | when |
|---|---|---|
| **subclass** | `class Mine(Renderer): name = "mine"` — defining the class registers it | you control the import; the shipped renderers do this |
| **decorate** | `@api.register_renderer` above the class | you want the registration visible at the definition site |
| **hand it over** | `api.build(corpus, genome, renderer=Mine(width=90))` | a renderer under development, one that needs constructor options, or a test that must not leak a global name |

`api.renderers()` lists what is registered. A fourth door exists for *installed* renderers: declare an entry point in the `phene_type.renderers` group and the name resolves without anyone importing your module —

```toml
[project.entry-points."phene_type.renderers"]
mine = "mypackage.renderer:MineRenderer"
```

A plugin that fails to import is skipped rather than allowed to break the shipped renderers; asking for its name then fails with the ordinary "unknown renderer" error, naming what *is* available.

Registering a second class under a name already taken raises `ValueError` rather than replacing it silently.

## 4. A complete renderer, start to finish

A **skeleton brush**: stamp a round nib along every centerline and let hygiene union the stamps. It is not a good renderer — the edges scallop and the terminals are all round — but it is a *whole* one, and it is written against nothing but `phene_type.api`.

<!-- renderer-example -->
```python
import math

from phene_type import api

_K = 0.5522847498307936      # circle-from-cubics constant


def _disc(cx, cy, r):
    """A circle of radius ``r`` as four closed cubic segments."""
    k = _K * r
    on = [(cx + r, cy), (cx, cy + r), (cx - r, cy), (cx, cy - r)]
    ctrl = [((cx + r, cy + k), (cx + k, cy + r)),
            ((cx - k, cy + r), (cx - r, cy + k)),
            ((cx - r, cy - k), (cx - k, cy - r)),
            ((cx + k, cy - r), (cx + r, cy - k))]
    return tuple((on[i], ctrl[i][0], ctrl[i][1], on[(i + 1) % 4])
                 for i in range(4))


def _at(cubic, t):
    """The point at parameter ``t`` of one cubic."""
    (x0, y0), (x1, y1), (x2, y2), (x3, y3) = cubic
    u = 1.0 - t
    a, b, c, d = u * u * u, 3 * u * u * t, 3 * u * t * t, t * t * t
    return (a * x0 + b * x1 + c * x2 + d * x3,
            a * y0 + b * y1 + c * y2 + d * y3)


def _length(cubic, steps=16):
    """Polyline length of one cubic — good enough to space the stamps."""
    points = [_at(cubic, i / steps) for i in range(steps + 1)]
    return sum(math.dist(points[i], points[i + 1]) for i in range(steps))


class SkeletonBrushRenderer(api.Renderer):
    """Stamp a round nib along every centerline; hygiene unions the stamps."""

    name = "skeleton-brush"

    def __init__(self, *, width=None, step=0.5):
        #: nib diameter in font units; ``None`` means the genome's stem width
        self.width = width
        #: stamp pitch as a fraction of the nib radius
        self.step = step

    def render(self, glyph):
        radius = 0.5 * (self.width if self.width is not None
                        else glyph.style.stem_width)
        pitch = max(self.step * radius, 1.0)
        contours = []
        for segment in glyph.segments:
            for cubic in segment.centerline:
                stamps = max(int(math.ceil(_length(cubic) / pitch)), 1)
                for i in range(stamps + 1):
                    x, y = _at(cubic, i / stamps)
                    contours.append(_disc(x, y, radius))
        contours = tuple(contours)
        return api.RenderedGlyph(
            name=glyph.name,
            contours=contours,
            advance=float(glyph.frame.body_right - glyph.frame.body_left),
            profiles=api.renderers.edge_profile(contours, glyph),
        )
```

Build a font with it:

```python
corpus = api.load_corpus()
genome = api.load_genome("neutral-grotesque")
result = api.build(corpus, genome, renderer=SkeletonBrushRenderer(), seed=7)
api.save_font(result.font, "skeleton-brush.otf")
```

101 compiled glyphs, 102 in the font (`.notdef` is the compiler's) — and the same for **all six shipped genomes**, which is §6's first checklist item and is gated by `test_the_toy_renderer_survives_every_shipped_genome`. Measured against the shipped `monoline` build of the neutral genome, both drawn on the same frame and registered on it, `n` scores a soft IoU of **0.919** — the same character, drawn a cruder way, which is what a toy renderer should score.

## 5. What the example teaches, and what it dodges

It is worth being explicit about *why* the nib is stamped rather than the centerline offset, because the reason is the first thing a real renderer has to solve.

An earlier version of this example emitted one **rectangular slab per cubic** plus a disc at each node. It built almost every glyph — and then failed hygiene's sanity pass on `A`:

```
A: rasterized outline encloses 2 region(s) but the resolved glyph declares
   1 closed counter(s)
```

At the apex, the two arms' slabs are butt-capped perpendicular to their own directions, so their inner corners cross each other and seal off a small triangle just under the point. That triangle is a *second* counter, and hygiene caught it, because the description says how many closed counters `A` has and the renderer disagreed. **Joins are the hard part of a stroking renderer**, and hygiene's counter check is the gate that will tell you when you have got one wrong. Stamping a nib sidesteps joins entirely, at the cost of a scalloped edge — which is exactly the trade a toy is allowed to make and `grotesque` is not.

The example also dodges, deliberately: `taper`, `contrast`, the terminal taxonomy, `renderer_params`, junction tapering, and overshoot on round extremes. `src/phene_type/render/grotesque.py` is where a real renderer's answers to those live.

## 6. Checklist before you call it done

* `api.build(corpus, genome, renderer=Yours())` succeeds on **every shipped genome** — five of them, `api.shipped_genomes()`.
* Two builds of the same inputs produce a **byte-identical** OTF (pass `epoch=` to pin the timestamps).
* Hygiene raises nothing: closed-counter counts match the descriptions, or — under `topology="declared"` (§8) — the number you state on each glyph.
* The frame check raises nothing, or you have declared the `ink_reach` your style needs (§8) and no more.
* Run `api.renderers.ink_pieces(result.outlines[name])` against `api.renderers.stroke_components(result.resolved[name])` over your glyphs. Under `topology="preserved"` an outline in more pieces than its skeleton has strokes is usually a terminal cut off or a speck left beyond a cut plane, which no counter count catches. The build does not refuse it — a style may draw separate dabs on purpose — but every shipped renderer that keeps the topology draws no more pieces than strokes on every shipped genome and the preview (`tests/test_ink_pieces.py`), and yours should say why if it does not.
* `api.evaluate(result)` runs — unless your renderer is a showcase (§8), which is not scored: `evaluate` raises `api.NotScoredError` for it. §a needs reference faces you probably do not have — that is expected and documented in `docs/API.md` §4 — but §b (junction density) and the structural checks score without them.
* No per-character special case anywhere in your code. If you needed one, the description language is missing something; say so.
* Every glyph draws the same with every spelling renamed — name, codepoint, segment, edge, node, junction, terminal and counter ids. The shipped renderers' tests check it over the whole corpus with one helper, `tests/renaming.py`, which a renderer keyed on any of those spellings fails.

## 7. What this contract does **not** carry

This page was dogfooded in 2026-09-03 by building a third renderer against it — `src/phene_type/render/serif.py`, the serif renderer built as the language's generalization test — with the standing instruction to reach past `phene_type.api` only where the public contract genuinely could not carry a quality renderer, and to record every such place. It could not carry seven of them. They are listed here rather than in a research document because a third party meets them on their first afternoon, and each one names the internal seam the shipped renderers use, so that "internal" is at least a known road and not a wall. Every row is a candidate for promotion; none is promised.

| # | what a quality renderer needs | where it lives today | why the public surface does not carry it |
|---|---|---|---|
| 1 | **stroke expansion** — offset rails fitted adaptively to cubics, `left_normal`, `line_cubic`, `quarter_arc`, `close_contour`, `orient_ccw`, `signed_area`, `stitch`, `reverse_path` | `phene_type.render.geom` | §4's worked example dodges every one of them by stamping a nib. A renderer that offsets a centreline re-implements the whole module, starting with an adaptive cubic fitter |
| 2 | **the §7.1 weight law** — weight from (role, tangent angle) with the §7.2 role table | `phene_type.model.weight.WeightLaw` | its own docstring calls it "the *only* copy in the code, so the table cannot drift". A third party has to write a second copy from ARCHITECTURE §7.1/§7.2's prose, which is exactly the drift the single copy exists to prevent. `ResolvedGlyph.style` gives `stem_width`, `contrast` and the per-role `params` — every input to the law, and not the law |
| 3 | **boolean ops** — union, difference, intersect, direction normalisation | `phene_type.hygiene` | §1's rule 3 ("overlap freely, hygiene unions your contours") covers a renderer that only ever *adds* ink. One that must **subtract** — `grotesque`'s cut trims, any notch, any ink trap — has no public door, and neither has one that wants to union before it computes its own edge profile |
| 4 | **the local half-width and the displaced centreline at a point** | `phene_type.render.grotesque._Stroke.half(u, side)` / `.centre(u)` | this is the load-bearing one. `Segment.centerline` is the resolved centreline *before* the renderer's own overshoot displacement (§7.3's rule is a renderer duty), and nothing public turns a parameter into a weight. A device that has to land exactly on another stroke's ink face — a serif, a ball, a spur — cannot find that face through `phene_type.api` |
| 5 | **which frame this glyph is drawn in** | nowhere: `Frame` carries `x_height`, `cap_height`, `ascender`, `descender` and no *kind* | serif craft differs by frame — a cap stem's head serif is two-sided (`I_head_span_over_cap_stem` 2.85 cap stems) where a lowercase ascender's is one-sided (`l_head_span_over_lc_stem` 1.92, all of it on one side). The serif renderer infers the frame from *which metric line the terminal lands on*, which is exact only while a genome keeps `ascender` and `cap_height` apart. **All five shipped genomes set them equal**, so under all five the inference is degenerate |
| 6 | ~~**a stroke's end that is also a junction**~~ — **CARRIED: `JunctionMember.stop`** | `ResolvedGlyph.junctions[*].members[*].stop` | B's and D's stems begin and end where a bowl attaches, so a renderer that reads only `terminals` draws **no serif at all** on either glyph — and none on the top of E, F, P, R, M, N or the heel of B, D, E, L. Seventeen sites then; eighteen since the double-storey a's stem foot, where its spur leaves the stem (2026-11-29). The terminal/junction line is drawn exactly where a *stroking* renderer needs it (a free end needs a cap, a meeting needs a join); a *device* renderer needs a third fact the model does not carry — **this stroke stops here**, whether or not another starts. Recovering them took a junction walk with a `kind` test, which was public but which the renderer had to know to do. **The corpus states it now** — `terminals: {<node>: {stop: true}}` — and it arrives as `stop` on the member whose stroke ends: cap what `terminals` lists, join what `junctions` lists, attach a device where a member says it stops. What is still the device's own is *which* device belongs there (a serif slabs a stem head, on a metric line), which is anatomy and not graph. Row kept, struck through, because the seam it names is the one a third party meets first |
| 7 | **opening a reference face** for `evaluate(references=…)` | `phene_type.evaluate.raster.load_font` | `api.evaluate`'s `references=` argument is the right seam and it works — it is how the serif renderer was scored against serif references without touching the shipped §a gate. But the `(label, font)` pairs it takes need a font object whose type is not public and whose loader is not exported |

Two more things a renderer author should know, neither of them a missing name:

* **`terminal.style: serif` is not the door to a serif.** ARCHITECTURE §5.2 reserves the value and describes it as "serif as attached component", and §1's rule 7 above tells you to raise `UnsupportedTerminal` on it. What neither says is that the value is **unusable for the thing it names**: setting `roles.terminal.style: serif` on a genome moves 35 of the corpus's 181 terminal positions (up to 35 font units), because the resolver's terminal-inset stage computes a cut plane only for `cut` and falls through to a bare perpendicular stub otherwise — so no lateral room is reserved for the serif at all. A serif renderer reads ordinary `cut` terminals and adds the device itself, which is what `src/phene_type/render/serif.py` does.
* **A serif is ink outside the body box, and §7.3 does not quite say so.** The frame obligation exempts "terminal styles that extend past their node", which is written for a device extending *along* a stroke (a `rounded` cap, a `pointed` taper). A serif extends *across* one. The serif renderer treats §5.2's "attached component" as covering it and does not clamp its serifs, clamping only the stroke body; the decision is recorded in that module, and it is unreviewed. What *is* enforced is §8's coarser bound: the serifs reach at most 0.93 stem widths past the body (the `u`'s foot, every shipped genome and the preview), inside the one stem every renderer is allowed, so the serif renderer declares nothing.

**Adding a genome is a path, not a file drop.** `api.shipped_genomes()` globs the package's own genome directory, and `phene-type eval` iterates whatever it returns, so dropping your genome in there changes what the shipped gate scores. Keep it outside and load it by path — `api.load_genome("genomes/mine.yaml")`, which §1's `load_genome` accepts and which is what the two serif genomes do.

## 8. Declaring what you relax

Every build-time check is on by default. A renderer whose style needs more room than the default contract gives says so on the class, and the check then holds it to what it said:

```python
class Splash(api.Renderer):
    name = "splash"
    relaxes = api.renderers.Relaxations(ink_reach=0.15)
```

A declaration is a `Relaxations` or the class is refused when it is defined; a negative or non-finite number is a `ValueError` there too. The build reads `relaxes` and `tier` off the **class** of the engine it is handed, and an instance that sets either attribute of its own is refused with a `ContractError` — so an instance cannot turn a check off or move itself out of the showcase tier; a renderer that needs different room for one engine is a subclass. What is not guarded is the class itself: reassigning `relaxes` on a class after it is defined is a new declaration, validated again and honoured on the next build. The build and `api.renderers.describe` both read the class when called, so they always report the same thing.

### The frame check: `ink_reach`

Every on-curve point of a glyph's cleaned outline must lie inside its **reach box**: the bounding box of the frame box (`body_left`..`body_right` by `descender`..`ascender`) together with the glyph's own centrelines, grown on every side by `style.stem_width + ink_reach × frame.upm`. The check runs after hygiene, whose extrema insertion makes the on-curve points the outline's exact bounds; a glyph with no strokes has nothing to check. A glyph that has strokes and whose cleaned outline is empty is refused outright with a `ContractError`: an empty outline would pass both this check and the counter check, so drawing nothing is never a way past either.

One stem is what a stroke drawn on a centreline at the box's edge may carry past it, and the standard renderers stay well inside: past the un-grown box, `grotesque` reaches at most 0.28 stem widths, `monoline` 0.38 and `serif` 0.93 (seed 7, every shipped genome, the slab serif among them). `ink_reach` is a fraction of the em, so a splash, a drop shadow or a swash that runs a tenth of an em further declares `ink_reach=0.1`. A glyph that reaches past its box raises `api.FrameError` (a `ContractError`, which is a `PheneTypeError`), naming the glyph, the side, the overflow in font units and the bound.

The box and the overflow are pure functions of the outline and the resolved glyph — `phene_type.render.frame.reach_box` and `ink_overflow` — so a renderer under development can measure how far it reaches before it decides what to declare.

This is a coarse guard and not §7.3's frame obligation itself, which is stated to a unit and remains the renderer's duty: the check catches ink that has gone somewhere no style puts it, and makes a style that goes there on purpose say so.

### The counter check: `topology`

Hygiene counts the enclosed regions of every cleaned outline and compares the count with a number (§5 shows it catching a join gone wrong). Whose number is the declaration:

| `topology` | `RenderedGlyph.closed_counters` | checked against |
|---|---|---|
| `"preserved"` (default) | must stay `None` — setting it is a `ContractError` | the description's closed counters |
| `"declared"` | must be set on **every** glyph, a whole number ≥ 0 — `None` is a `ContractError` | the number you set |

`declared` is for a style that changes a letter's topology on purpose — an inline that splits a stem into two outlines, a stencil that breaks a bowl open, a fill that closes a counter. It does not turn the check off: a renderer that says 0 and draws an `o` with its hole still open fails exactly as a preserved one would, so the number has to come from what the renderer knows it drew.

```python
class Filled(api.Renderer):
    relaxes = api.renderers.Relaxations(topology="declared")

    def render(self, glyph):
        ...                                   # ink every counter solid
        return api.RenderedGlyph(..., closed_counters=0)
```

### The tier: `standard` or `showcase`

`Renderer.tier` is `"standard"` unless the class says `"showcase"`, and any other value is refused when the class is defined or registered. A **showcase** renderer is one whose purpose is to look unlike the reference population — a stencil, a neon tube, a splash. It is held to every build-time check, exactly as a standard renderer is: determinism, hygiene, the counter check against what it declares and the frame check against the `ink_reach` it declares. What it is not is **scored**: the population-similarity gates measure how close a build sits to the reference faces, which is the wrong question for a renderer built to sit far from them, so `api.evaluate` raises `api.NotScoredError` (a `PheneTypeError`, not a `ContractError`) on a showcase build and `phene-type eval --renderer <showcase>` exits with that message before building anything. `glyph_shape` and `compare_glyphs` still work on two builds of your own.

`api.renderers.describe(name_or_instance)` returns what a renderer declares — an `api.renderers.RendererInfo` of `name`, `tier`, `relaxes` — and `api.renderers.showcase()` lists the registered showcase names. A build records its renderer's tier as `BuildResult.renderer_tier`.

## 9. Irregularity without identity: deterministic noise

A playful renderer wants every glyph to wobble a little differently, as if drawn by hand, and rule 1 forbids `random`. The way through is to seed the noise from what the glyph *is drawn as*, never from which character it is:

```python
from phene_type.api import renderers

seed = renderers.geometry_seed(glyph)                 # 64-bit, from the centrelines
dx = renderers.value_noise(seed, segment.order, t)    # smooth, in [-1, 1]
d = renderers.value_noise_2d(seed, 0, x / 40, y / 40) # a 2-D field, one channel per axis
```

* **`geometry_seed(glyph, salt=0)`** hashes every segment's centreline in emission order, each coordinate quantised to a quarter-unit cell, with `blake2b`. It reads no name, id, codepoint or role. Two glyphs with the same skeleton get the same seed — that is rule 4, not a collision — and `n` and `h` differ. `salt` gives one glyph several independent seeds.
* **`value_noise(seed, channel, t)`** and **`value_noise_2d(seed, channel, x, y)`** are lattice noise: a hashed value at each integer point, blended by a quintic smoothstep, so the noise is continuous with continuous first and second derivatives. The feature size is one unit of the input, so scale `t` (or `x`, `y`) for a coarser or finer wobble. `channel` is an int that splits one seed into independent streams — one per `Segment.order`, one per axis.

The numbers are the same in every process and on every machine (no builtin `hash()`, no clock), and a last-ulp difference in a resolved coordinate cannot change a seed: the resolver rounds coordinates to six decimals, and the cells' edges are set half a millionth of a unit off that grid (at `k / 10⁶ + 0.5 × 10⁻⁶`), so no resolved coordinate lies within 0.5 × 10⁻⁶ units of one — thousands of times the error any platform's arithmetic adds. (Cells centred on quarter units would put their edges on the odd eighths, which resolved coordinates do land on.) A coordinate you compute yourself, off that grid, has no such margin. The other side of that: **a genome change that moves a glyph's skeleton at all reshuffles that glyph's noise entirely.** There is no "the same wobble, slightly moved"; a moved glyph draws a fresh pattern. Noise drawn any other way — from the name, from a counter kept between calls, from anything but the `ResolvedGlyph` in hand — breaks rule 1, and ARCHITECTURE §7.3 says so.
## 10. Redrawing the skeleton: `deform`

A renderer may move the skeleton before it strokes it — lean it, bulge it, wobble it. Moving only `segment.centerline` is not enough: junction positions and tangents, terminal positions and directions and counter mouths would still describe the glyph as it was. `api.renderers.deform(glyph, field)` applies one point mapping `field(point) -> point` to all of them and returns a new `ResolvedGlyph`, so a playful renderer is a few lines on top of any other. Here §4's brush, leaning twelve degrees:

<!-- deform-example -->
```python
import math

from phene_type import api


class SlantedBrushRenderer(SkeletonBrushRenderer):
    """§4's brush, drawn leaning twelve degrees about the baseline."""

    name = "slanted-brush"
    #: the lean carries the ascenders about 0.16 em past the upright frame
    relaxes = api.renderers.Relaxations(ink_reach=0.2)

    def render(self, glyph):
        slant = math.tan(math.radians(12))
        base = glyph.frame.baseline

        def lean(point):
            x, y = point
            return (x + (y - base) * slant, y)

        return super().render(api.renderers.deform(glyph, lean))
```

What to know about it:

* Each cubic is split into `subdivide` (default 4) equal-parameter pieces. An affine field — a slant, a scale — is reproduced exactly; a smooth curved one is followed to within the Hermite remainder, which falls as `subdivide⁻⁴` (measured on the corpus for a wave that moves points by up to 12 units, 10 across and 6 up: 0.42 units at 4 pieces, 0.031 at 8, 0.0021 at 16). The field is differentiated numerically, so it must be smooth.
* The field must keep orientation: where `deform` reads its Jacobian (every split point) the determinant must be positive, or it raises `ValueError`. A mirror, or a wave strong enough to fold the glyph over itself, swaps the left and right of every stroke, and a counter span's `side` — which a renderer reads to pick the rail facing the counter — would then name the wrong one. A fold that opens and closes between two split points is not detected.
* A counter span's `t0`/`t1` stay valid because every cubic gets the same number of equal-parameter pieces. Cut planes stay as resolved: a `horizontal` or `vertical` reference is a plane of the frame, which does not move, so a slanted stem still ends square on the baseline; `perpendicular` follows the new stroke direction by itself. A `taper`'s arc-length slice is kept, so a field that stretches one part of a stroke more than another shifts where a width falls along it, and a terminal's `swell` and `style` are kept as resolved.
* Junction member tangents and terminal directions are re-read from the moved centreline ends, as the resolver reads them: past any cubic shrunk to a point, which has no direction. Under the identity field every angle stays as resolved.
* `frame` and `style` are unchanged, and nothing is exempted: the result is checked like any other drawing. The frame check (§8) reads the ink against the reach box of the glyph the build handed over — the frame and the centrelines as resolved, not as moved — so a field that carries ink more than a stem past it needs a declared `ink_reach`, which is why the example states one: twelve degrees at the ascender is about 0.16 em. And the counter check reads the closed counters the description declares: a field that pinches a counter shut fails the build, as it should.

## 11. The showcase renderers

Renderers with `tier = "showcase"` that ship with PheneType. Each draws the same descriptions and genomes in a way the reference fonts never are, and is held to every build-time check.

All four read their options the same way (`src/phene_type/render/options.py`). An option is a constructor keyword or a key in the genome's `renderer_params.<renderer>` block, and **the constructor wins**, then the genome, then the default. An unknown key in either is a `ValueError` naming it and the renderer's options, so a misspelling is never silently ignored; a bool, a string, an infinity or a NaN where a number belongs is a `ValueError` too. The genome schema checks only that `renderer_params` maps a renderer to a mapping: it cannot know a renderer's options, so the renderer checks the keys.

### `broadnib`: a broad-edged pen

Writes the skeleton with a broad nib held at one angle. A stroke's thickness comes from the pen, not from the weight law: thick where the stroke runs across the nib, hairline where it runs along it, and every free end cut on the nib's slant. Contrast, role weights, tapers and terminal styles are not read — a renderer may take the skeleton and ignore the weight model entirely.

The rule: the nib is a rectangle `nib_width` long and `nib_thickness` thick at `nib_angle`, and the ink is that rectangle swept along every centreline. Where the travel direction lies between two of the rectangle's edge directions, the corners furthest left and right of travel stay the same corners, and the sweep is the region between two translated copies of the centreline — exact cubics, never folded. The stretches end where the tangent turns parallel to an edge (a quadratic in `t`), and the rectangle itself is stamped there and at every path end. Across a straight stroke at angle θ the ink is `nib_width·|sin(θ − nib_angle)| + nib_thickness·|cos(θ − nib_angle)|` thick, which the tests measure.

It declares nothing. Counters are preserved on every shipped genome at the defaults, and the pen reaches at most 0.57 stems past the frame box (seed 7, all five shipped genomes), inside the one stem every renderer is allowed.

Options: `nib_width` and `nib_thickness` in font units, defaulting to 1.25 and 0.08 lowercase stems so the whole font is written with one pen, and `nib_angle` in degrees, default 30.

### `inline`

An inline display face: the `grotesque` letter with a thin white line cut down the middle of every stroke, stopped short of the stroke's free ends so it stays enclosed in ink, and carried unbroken through every junction.

* **Where the line goes.** Its edges are the grotesque body's two rails interpolated `(1 ± inline_width) / 2` of the way across, so it is `inline_width` × the local weight wide and centred in the drawn stroke even where the body displaces its centreline for overshoot or thins it at a junction. Lines meeting at a junction run to one point and a round disc joins them; the point is the junction's node unless that is too near the outline (a joint drawn at the letter's edge), and then it moves into the ink along the members' mean direction. A line end too near the outline is drawn back along the stroke. The pieces of the line overlap, so they are unioned into one shape before it is cut out of the body: skia's difference against overlapping clip contours once returned an eight's inner ink as paper.
* **Which strokes get one.** A stroke is lined when at least `min_span` stems of it remain after each free end is pulled back by `end_gap` × its weight, and it stays at least `min_weight` stems heavy along that span, read clear of its junctions. A dot is too short by that rule and stays solid, as do the dollar's short stem pieces and the spur of a double-storey a.
* **What it declares.** `Relaxations(topology="declared")`: every separate line is an extra enclosed region. The number it states on each glyph comes from the skeleton, not from its own drawing — the description's closed counters plus the connected components of the lined strokes, joined through shared junctions and wherever two strokes' lines overlap without one (the two rings of an eight). The build's raster count then checks the drawing against that claim independently. The ink never leaves the grotesque body, so no `ink_reach` is declared.
* **Options**: `inline_width` (0.2; 0 reproduces `grotesque` exactly), `end_gap` (1.0 weights), `min_weight` (0.35 stems), `min_span` (0.36 stems: under the shortest lined span in the shipped builds, the comma's tail at 0.381 on the grotesque builds; the humanist comma's 0.297 stays unlined).

### `handdrawn`

The skeleton redrawn by a confident marker-pen hand: letters lean and bounce a little, strokes bow instead of running dead straight, the pen's width breathes along each stroke, and every end and joint is round. No two skeletons wobble alike — the `n`'s stem and the `h`'s stem, one line as resolved, bow differently — and every build is byte-identical (`src/phene_type/render/handdrawn.py`).

The rule: three seeds come from `geometry_seed` (§9). The glyph goes through `deform` (§10) with one field — a per-glyph rotation, slant and vertical bounce, plus a low-frequency `value_noise_2d` displacement whose feature size and amplitude are fractions of the x-height, so every genome wobbles in proportion. The displacement shrinks where a closed counter is narrow, so a small eye is never pinched shut. Segments that meet end to end with one tangent and one role are one pen stroke (read from the geometry, not from the parent edge); each is drawn with two rails fitted by `geom.fit_function` at a half-width that runs on noise along the arc length around the role's reference weight (a crossbar lighter than a stem), with a round cap at each end. An end that lands on a narrower stroke is eased inside it, a free dot is dabbed rather than drawn as a capsule, and a closed loop is two halves that overlap by one cubic, so no two caps sit on one another.

It declares `Relaxations(ink_reach=0.05)` and nothing else: `topology` stays `"preserved"`. At the default wobble the ink stays within the one stem every renderer is allowed; at `wobble=1`, over hand seeds 0 to 5 and every shipped genome, it reaches at most 0.025 em past it (the lean carries an ascender or a bar sideways), and 0.05 leaves room for a seed nobody measured.

Options: `wobble`, 0 to 1, default 0.7, scales every irregularity at once, and `wobble=0` draws the resolved skeleton as a plain round-capped stroke at the role widths; `seed`, a whole number in the signed 32-bit range, default 0, picks a different hand.

### `stencil`

The `grotesque` letter cut by **bridges** — narrow vertical slots — so that nothing is enclosed, as a physical stencil needs (`src/phene_type/render/stencil.py`). Every closed counter is a hole in the grotesque outline; the counter's boundary walk finds it, and a slot is cut through the ink straight above and straight below the hole at its horizontal middle. A slot is sized from the wall it cuts: it starts inside the hole and runs a quarter stem past the wall's far face, less where the next stroke out is nearer, so it never nicks another stroke; it is narrowed to half the hole's width where the hole is narrower than the slot. A wall that two counters share (the eight's waist) is cut once, and a slot on or within half a stem of a junction (an apex, a tee, a crossing; not a `tangent`) is left uncut wherever every hole still reaches the outside without it — so A keeps only its bar cut (its top slot would run up through the apex node itself) and B and R keep their waists whole (a junction lies a quarter stem or less beside each waist slot). A glyph with no closed counter is grotesque's outline unchanged.

It declares `Relaxations(topology="declared")` and states `closed_counters=0` on every glyph, so hygiene's raster count verifies that every counter really was opened. It only removes ink, so it reaches exactly as far as `grotesque` and declares no `ink_reach`. The bridges take at most 7.9 % of a glyph's ink (seed 7, every shipped genome). Options: `bridge`, the slot width in stems (default 0.45, at least 0.05: a slot under about 0.012 stems is not cut at all, and 0.02 is still too narrow for the raster count to see through), and `bridges`, which walls of each counter are cut — `"both"` (default), `"top"` or `"bottom"`.
