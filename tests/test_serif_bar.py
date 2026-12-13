"""The serif bar: what a serif draft must read before it is offered as shipped.

TEST-PLAN, the decision of 2026-12-05.  The bar is ``tools/eval_serif.py``'s
``BAR``, 0.75, on the gated median soft IoU (the §a gated set, the letters and
figures) against the medoids of the draft's own style, renderer ``serif``,
seed 7, epoch 0.  ``python tools/eval_serif.py --bar`` prints the reading.

Two things are held here:

* **the slab's reading is a ratchet** (``HELD``): it may rise, and when it
  does the held value is raised to it; it may not fall.  It needs the
  population's faces and the style-space embedding, neither of which is
  tracked, so it is ``slow`` and skips without them, as tier 2 does.
* **no serif genome ships below the bar**, read off the held values and the
  shipped list alone, so it runs in the fast suite with no font at all.
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

from phene_type import api

ROOT = Path(__file__).resolve().parents[1]

#: The last reading of each serif genome the bar is held on, rounded as §a
#: rounds it (four places).  serif-slab, 2026-12-05: 0.7446 over the 62 gated
#: glyphs, read on the tree that carries both the diagonals' derived widths
#: (0.7432 alone) and the J's baseline form (0.7454 alone); it stood at 0.7378
#: before either.  The neutral grotesque under the grotesque renderer reads
#: 0.5786 gated against the same set.  2026-12-05: 0.7457, with the t's
#: stem on the serif class's mean; 0.7467 with the one's width derived.
#: 2026-12-06: 0.7517, on the tree that carries the e's bar on its subclass
#: and the e's and c's long tail (the tails move the e 0.8487 -> 0.8524 and
#: the c 0.8663 -> 0.8691 and leave the median where the bar put it).
#: 2026-12-06: 0.7728, with a diagonal's wings on its class's reaches
#: (0.7712), the m's width name derived (0.7717) and the k on its own width.
#: 2026-12-06: 0.7776, with R's, P's and D's round bowl at the slab faces'
#: shares.
#: 2026-12-06: 0.7817, with R7 reading a teardrop past the frame as reach
#: (the f and the r on their rows).
#: 2026-12-06: 0.7831, with the f's hanging hook.
#: 2026-12-10: 0.7830, read again on the refitted outline
#: (`hygiene.refit_curves`): every outline moves by at most 0.25 units before
#: rounding, and the f, a median glyph, reads 0.7845 -> 0.7842.  The decision
#: is recorded in docs/TEST-PLAN.md (section b, "Held readings read again on
#: the refitted outline").
#: 2026-12-13: 0.7845, with the a's bowl bottom on the serif column (the a
#: 0.7744 -> 0.7849).
#: 2026-12-13: 0.7842, with the inside corners drawn at their class's
#: measured radius, 0 (T 0.5937 -> 0.5915, H 0.6480 -> 0.6465, A 0.7993 ->
#: 0.7981, K 0.6373 -> 0.6364), by the dated decision in docs/TEST-PLAN.md
#: (section b, "inside corners drawn sharp").
#: 2026-12-13: 0.7910, with the K's and k's knees on their class's rows
#: (`placed: root`): K 0.6364 -> 0.7978 and k 0.8262 -> 0.8792, so the K
#: passes the median and the 62 gated glyphs' middle pair is the a (0.7843)
#: and the K.
#: Otherwise only ever raised, to what the tree reads.
HELD = {"serif-slab": 0.7910}


def _tool():
    if str(ROOT / "tools") not in sys.path:
        sys.path.insert(0, str(ROOT / "tools"))
    spec = importlib.util.spec_from_file_location(
        "eval_serif", ROOT / "tools" / "eval_serif.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _set_on_disk(genome: str) -> bool:
    """The draft's own style's set resolves here and every face is present."""
    try:
        chosen = _tool().select_roles(genome)
    except (SystemExit, OSError, KeyError, ValueError):
        return False
    return all(Path(str(row["_path"])).is_file() for row in chosen)


def test_the_bar_is_the_one_the_test_plan_states():
    assert _tool().BAR == 0.75
    text = (ROOT / "docs" / "TEST-PLAN.md").read_text(encoding="utf-8")
    assert "the serif bar is 0.75" in text


def test_no_serif_genome_ships_below_the_bar():
    """A shipped genome drawn by ``serif`` carries a held reading at the bar.

    ``serif-slab`` ships (2026-12-07) at its held reading, 0.7910 since 2026-12-13, so the
    check binds
    on it; promoting another serif genome without a reading at or above the
    bar fails here.
    """
    bar = _tool().BAR
    checked = []
    for name in api.shipped_genomes():
        genome = api.load_genome(name)
        if genome.renderer != "serif":
            continue
        assert name in HELD, f"{name} ships drawn by serif with no reading"
        assert HELD[name] >= bar, f"{name} ships at {HELD[name]} < {bar}"
        checked.append(name)
    assert "serif-slab" in checked, checked
    for name, reading in HELD.items():
        if reading < bar:
            assert name not in api.shipped_genomes(), name


@pytest.mark.slow
@pytest.mark.parametrize("genome", sorted(HELD))
def test_the_held_serif_reading_does_not_fall(genome):
    if not _set_on_disk(genome):
        pytest.skip(f"{genome}'s reference set is not on this machine "
                    f"(fetch the population with tools/fetch_fonts.py and "
                    f"build the style-space embedding)")
    row = _tool().bar_reading(genome)
    assert row["n"] == 62, row
    assert row["median"] >= HELD[genome], (
        f"{genome}: gated median soft IoU {row['median']} fell below the "
        f"held {HELD[genome]} (renderer serif, seed 7, epoch 0, against "
        f"{', '.join(row['references'])})")
