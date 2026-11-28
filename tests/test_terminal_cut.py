"""The terminal-cut probe: the cut tilt at a cardinal terminal.

The shipped ``humanist`` genome sets one terminal dial for the whole face --
``terminal: {style: sheared, shear_reference: perpendicular, angle: 14}`` -- and it
reaches every one of the build's 180 terminals.  The corner-orientation probe
(``EVALUATION-POPULATION.md`` §4.4) reads every DIAGONAL terminal the corpus
authors on a corner as horizontal on all 72 faces, so the genome is
contradicted by its own class there.  This probe measures the terminals that
dial governs which the corner probe does not reach --
a vertical stem's foot and head, and a horizontal bar's free end, which
between them are 127 of the 180 -- over the same population and with the same
class split.

What each test below pins:

* the 12 rows are in the bound artifact, over the bound population, and
  ``phene-type evidence`` can re-check them;
* **the population's answer**: every face cuts these terminals square to the
  frame, the humanist class included;
* **where our own build sits** -- the gate.  Under the face-level dial alone
  it read its dial exactly at all twelve, against a humanist class that reads
  square; with ``terminal_roles:`` the same twelve read square.  The
  grotesque control reads square either way, which is what says the probe is
  reading the plane and not the genome;
* the rows the **control rule** held back, and why: a row lands only if it
  recovers the control builds' known planes, and five did not;
* the probe reproduces the published numbers on the cheap half of its
  replication set.

``terminal_roles:`` is what makes the humanist genome cut square at every role
measured here, so the two tests written to be flipped are flipped and say so
in their own docstrings.  What did NOT move is the measurement -- every
population number and every reference reading below is the probe's own.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from phene_type.schema.evidence_check import default_verdicts_path, load_wide
from conftest import requires_replication_set
from snapshot import snapshot

TOOLS = Path(__file__).resolve().parents[1] / "tools"
BATCH = "terminal-cut"
LANDED_ROWS = 12

#: below this the probe's own census calls a face `square`; the humanist
#: class's largest reading on a landed row is 7.04 and its largest mean 0.54
SQUARE_DEG = 5.0

#: what `shear_reference: perpendicular` with `angle: 14` puts in the ink
DIAL_DEG = 14.0


@pytest.fixture(scope="module")
def wide():
    return load_wide()


@pytest.fixture(scope="module")
def probe():
    """The probe module itself, imported the way the tools import each other."""
    sys.path.insert(0, str(TOOLS))
    import measure_terminal_cut  # noqa: E402

    return measure_terminal_cut


@pytest.fixture(scope="module")
def rows(probe):
    return list(probe.NEW_ROWS)


@pytest.fixture(scope="module")
def blob():
    """The probe's per-face table -- UNTRACKED and gitignored
    (BOUNDARIES §3), so the census tests skip without it.  Every
    load-bearing claim is asserted against `verdicts.json` and
    `domains.json`, which are tracked."""
    path = default_verdicts_path().with_name("terminal-cut.json")
    if not path.exists():
        pytest.skip("refdata/wide/terminal-cut.json not present "
                    "(gitignored; run tools/measure_terminal_cut.py)")
    return json.loads(path.read_text(encoding="utf-8"))


# ---------------------------------------------------------------------------
# the landing
# ---------------------------------------------------------------------------

def test_tc_the_batch_owns_12_rows_of_the_artifact(rows):
    """The rows tagged `terminal-cut` are these 12, and no other.

    There is no landing ORDER to assert: the append-only discipline is
    retired -- BOUNDARIES §2 rule 7's amendment -- and
    `verdicts.json` is regenerated whole by `tools/regenerate_evidence.py`,
    sorted by measure name.
    """
    snapshot("landed row count", len(rows))
    all_rows = json.loads(default_verdicts_path().read_text(encoding="utf-8"))
    landed = [r for r in all_rows if r.get("batch") == BATCH]
    assert sorted(r["measure"] for r in landed) == sorted(rows)
    assert {r["corpus"] for r in landed} == {"wide2"}
    domains = json.loads(
        default_verdicts_path().with_name("domains.json").read_text())["measures"]
    for row in landed:
        entry = domains[row["measure"]]
        assert entry["domain"] == "angle"
        assert entry["space"] == "ink"
        assert entry["reference"].endswith("SIGNED")
        assert entry["subject"] == row["measure"].split("_", 1)[0]


def test_tc_every_row_is_a_degree_row_over_the_bound_population(wide, rows):
    """No subset rows.  The n's under 72 are guard skips -- a serif whose
    bracket enters the stem band, a T whose bar end carries one -- never a
    population the probe chose."""
    for measure in rows:
        row = wide.rows[measure]
        assert row["unit"] == "deg"
        assert "SUBSET-POPULATION" not in row.get("flags", ())
        assert row["n"] >= 55, measure
        assert row["classes"]["sans/humanist"]["n"] == \
            wide.rows[rows[0]]["classes"]["sans/humanist"]["n"], measure
    snapshot("humanist class size",
             wide.rows[rows[0]]["classes"]["sans/humanist"]["n"])
    for measure in ("H_foot_shear_tilt_deg", "I_foot_shear_tilt_deg",
                    "H_head_shear_tilt_deg", "I_head_shear_tilt_deg"):
        assert wide.rows[measure]["n"] == 72, measure


# ---------------------------------------------------------------------------
# the population's answer
# ---------------------------------------------------------------------------

def test_tc_no_class_tilts_a_cardinal_terminal(wide, rows):
    """The finding, from the artifact's own numbers.

    At every one of the twelve terminals each of the three SANS classes' means
    sits inside a degree of square, and the humanist class -- the one the
    genome claims a 14-degree pen for -- is square too.  The serif class is
    allowed 5: a serifed head's slab is not quite symmetric about the stem, so
    the weighted face tips a little.  The verdict column says FREE on all
    twelve, which is ``analyze_wide``'s near-zero rule, not a disagreement;
    the claim is the mean and the max, and their sizes are snapshots.
    """
    worst_mean = worst_reading = population_reading = 0.0
    for measure in rows:
        row = wide.rows[measure]
        assert row["verdict"] == "FREE"
        assert abs(row["mean"]) < 2.0, (measure, row["mean"])
        for klass in ("sans/grotesque", "sans/humanist", "sans/geometric"):
            stats = row["classes"][klass]
            assert abs(stats["mean"]) < 1.0, (measure, klass, stats["mean"])
        assert abs(row["classes"]["serif"]["mean"]) < 5.0, measure
        humanist = row["classes"]["sans/humanist"]
        worst_mean = max(worst_mean, abs(humanist["mean"]))
        worst_reading = max(worst_reading,
                            abs(humanist["min"]), abs(humanist["max"]))
        population_reading = max(population_reading,
                                 abs(row["min"]), abs(row["max"]))
    # the humanist class's own worst mean and worst single reading, and the
    # largest reading anywhere in the population
    snapshot("humanist worst class mean deg", round(worst_mean, 2), tol=0.01)
    snapshot("humanist worst reading deg", round(worst_reading, 2), tol=0.01)
    snapshot("population worst reading deg", round(population_reading, 2),
             tol=0.01)


def test_tc_the_census_is_square(blob, probe, rows):
    """The probe's own per-face classification over the landed rows: the
    readings are square almost everywhere, and none is turned."""
    keys = [m[:-len("_shear_tilt_deg")] for m in rows]
    total = {"square": 0, "oblique": 0, "turned": 0, "pointed": 0}
    humanist = dict(total)
    for key in keys:
        for kind, count in blob["census"][key]["all"].items():
            total[kind] += count
        for kind, count in blob["census"][key]["humanist"].items():
            humanist[kind] += count
    assert total["turned"] == 0 and humanist["turned"] == 0
    snapshot("census over all faces", total)
    snapshot("census over the humanist class", humanist)
    # every landed row is read by every face of the class
    assert sum(humanist.values()) % LANDED_ROWS == 0


def test_tc_the_control_rule_held_five_rows_back(blob, probe):
    """A row lands only if it recovers the control builds' known planes.

    Five did not, each for a stated reason, and none of them is in the bound
    artifact.  The two c rows are the important ones: our grotesque build
    resolves c's terminal HORIZONTAL by construction and the probe reads its
    face 37 degrees off, so the aperture terminal -- the one
    ``corpus/params.yaml`` already marks `unobserved` for ``$terminal.angle``
    -- is still not measured.
    """
    assert set(probe.NOT_LANDED) == {"l_foot", "n_head", "r_head",
                                     "c_upper", "c_lower"}
    assert not (set(probe.NOT_LANDED) & {m[:-len("_shear_tilt_deg")]
                                         for m in probe.NEW_ROWS})
    all_rows = json.loads(default_verdicts_path().read_text(encoding="utf-8"))
    bound = {r["measure"] for r in all_rows}
    for key in probe.NOT_LANDED:
        assert f"{key}_shear_tilt_deg" not in bound, key
        assert blob["census"][key]["all"]              # measured all the same
    snapshot("c_upper ours/grotesque reading",
             probe.EXPECTED["c_upper"]["ours/grotesque"], tol=0.01)
    snapshot("c_upper ours/grotesque face from horizontal deg",
             round(blob["ours"]["grotesque"]["c_upper"]
                   ["face_from_horizontal_deg"], 2), tol=0.01)


# ---------------------------------------------------------------------------
# where our own build sits -- the gate
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def ours(probe):
    """The shipped humanist, built as the probe builds it (seed 7)."""
    name, renderer, genome = probe.OURS_BUILDS[0]
    assert name == "humanist"
    return probe.build_ours(renderer, genome)


def test_tc_our_humanist_build_resolves_a_cardinal_at_the_measured_roles(
        ours, probe):
    """The plane is read live off the resolver rather than off a table.

    Under the face-level dial alone every terminal carries ``perpendicular``
    and 14 -- one dial, reaching everything.  With ``terminal_roles:`` the
    build resolves a CARDINAL plane at most of them and keeps the oblique at
    the ones that end a curve, and the ink at the twelve landed terminals
    reads the 0 that implies.  Both halves are asserted, because "the oblique
    is gone" would be a different and wrong claim: this genome is still a pen
    face where the pen is the only evidence there is.
    """
    terminals = [t for glyph in ours.resolved.values()
                 for t in glyph.terminals]
    square = [t for t in terminals if t.shear_angle_deg == 0.0]
    oblique = [t for t in terminals if t.shear_angle_deg == DIAL_DEG]
    assert square and oblique
    assert len(square) + len(oblique) == len(terminals)
    snapshot("terminals in the humanist build", len(terminals))
    snapshot("square terminals", len(square))
    assert {t.shear_reference for t in square} == {"horizontal", "vertical"}
    assert {t.shear_reference for t in oblique} == {"perpendicular"}
    got = probe.measure_ours(ours)
    for key, *_ in probe.TERMINALS:
        if f"{key}_shear_tilt_deg" not in probe.NEW_ROWS:
            continue
        reading = got[key]["cut_tilt_deg"]
        assert got[key]["kind"] == "square", key
        assert abs(reading) < SQUARE_DEG, (key, reading)
        assert round(reading, 2) == probe.EXPECTED[key]["ours/humanist"], key


def test_tc_our_humanist_build_now_reads_square_at_every_landed_terminal(
        probe, wide, rows):
    """Our own build reads square where its own class reads square.

    The contradiction this gate replaces: ``perpendicular`` + ``angle: 14`` is
    +14 at every terminal in the face by construction, while the humanist
    class the genome declares reads square at all twelve.  With
    ``terminal_roles:`` the genome cuts square at every role measured here, so
    our own build sits inside its own class's band instead of six degrees
    outside it.  The grotesque control does not move, which is what says the
    probe is still reading the plane and not the genome.
    """
    for measure in rows:
        key = measure[:-len("_shear_tilt_deg")]
        reading = probe.EXPECTED[key]["ours/humanist"]
        assert reading is not None, key
        assert abs(reading) < SQUARE_DEG, (key, reading)
        humanist = wide.rows[measure]["classes"]["sans/humanist"]
        assert reading <= humanist["max"] + SQUARE_DEG, (
            key, reading, humanist["max"])
        # ...and it is not the dial, which is the other half of the claim
        assert abs(reading - DIAL_DEG) > 6.0, (key, reading)
        control = probe.EXPECTED[key]["ours/grotesque"]
        assert abs(control) < 1.0, (key, control)


def test_tc_the_humanist_genome_scopes_its_dial_by_stroke_role():
    """The humanist genome scopes its terminal dial by stroke role.

    The contradiction this replaces -- one ``roles: {terminal: ...}`` block for
    the whole face, because the language had no way to say "square here,
    oblique there" and ``cap_roles`` scopes by FRAME, not by the stroke's role.
    ``terminal_roles:`` is that missing scope.  The face-level block is
    unchanged and is the FALLBACK: it still says every terminal is ``cut``, and
    its plane is what a role the overlay does not name would take.
    """
    from pathlib import Path as _Path

    import yaml

    from phene_type.model.weight import ROLES

    root = _Path(__file__).resolve().parents[1]
    genome = yaml.safe_load(
        (root / "genomes" / "shipped" / "humanist.yaml").read_text())
    terminal = genome["roles"]["terminal"]
    assert set(terminal) == {"style", "shear_reference", "angle"}
    assert terminal["style"] == "sheared"
    assert terminal["shear_reference"] == "perpendicular"
    assert terminal["angle"] == 14
    assert "terminal" not in genome.get("cap_roles", {})

    overlay = genome["terminal_roles"]
    # every anatomy role stated, so no terminal takes the fallback by accident
    assert sorted(overlay) == sorted(ROLES)
    square = {role for role, block in overlay.items()
              if (block["shear_reference"], block["angle"]) == ("auto", 0)}
    oblique = {role for role, block in overlay.items()
               if (block["shear_reference"], block["angle"])
               == ("perpendicular", 14)}
    assert square | oblique == set(ROLES)
    # the roles MEASURED here cut square: stem feet and heads, bar ends,
    # the arch terminal `u_head` reads, a's spur, the dot device's two ends,
    # and the corner probe's diagonals on `arm` and `leg`
    assert square == {"arm", "crossbar", "leg", "shoulder", "spur", "stem",
                      "tittle"}
    # ...and the roles that end a CURVE keep it, because nothing measures them
    assert oblique == {"bowl", "ear", "link", "loop", "spine", "tail"}


# ---------------------------------------------------------------------------
# the reproduction guard
# ---------------------------------------------------------------------------

@requires_replication_set   # the rule resolves the set only where the fonts and the embedding are
def test_tc_the_probe_reproduces_its_published_replication_readings(probe):
    """`python tools/measure_terminal_cut.py --check` runs this and the two
    builds besides; the reference half is the part cheap enough for the suite.
    Three humanist faces are in it so the guard cannot pass with the class
    under study deleted.
    """
    faces = {label: probe._readings(probe.measure_face(profile))
             for label, profile in probe.replication_profiles()}
    from phene_type.evaluate import subsets
    roles = {role for role, *_ in subsets.reference_roles(
        refdata=Path(__file__).resolve().parents[1] / "refdata")}
    assert set(faces) == roles
    for key, *_ in probe.TERMINALS:
        for face, expected in probe.EXPECTED[key].items():
            if face.startswith("ours/"):
                continue
            assert faces[face].get(key) == expected, (key, face)
