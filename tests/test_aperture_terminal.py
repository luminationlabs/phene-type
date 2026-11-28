"""The aperture-terminal probe: a cut plane at the end of a curve.

The `humanist` genome's `terminal_roles` overlay leaves six roles -- `bowl`,
`spine`, `tail`, `ear`, `link`, `loop`, **43 terminals** -- on
``perpendicular`` / 14 because no probe reached them.  Two earlier probes had
tried: both locate a cut face by fitting the stroke's rails to STRAIGHT lines
and watching them depart, and at the free end of a curve there is under two
stroke widths of rail to fit.  This probe fits no rail at all -- it finds the
two corners where the cut crosses the rails and fits the arc between them.

What each test below pins:

* the 13 rows are in the bound artifact, over the bound population, typed as
  angles, and ``phene-type evidence`` can re-check them;
* **the control rule**, which is the reason to believe any of it: at every one
  of the 16 terminals in the table the probe recovers the plane BOTH control
  builds' own genomes resolve there, to within a degree -- and those two
  genomes disagree at every one (``auto`` / 0 against ``perpendicular`` / 14),
  so a probe that reproduces both is reading the plane and not the letter.
  One reading is a skip, not a recovery: the humanist six's head, since it
  ends at its class's height (2026-11-23), is no separate ink run anywhere
  in six_upper's window -- the locator's own guard, the form 5 of the
  humanist class's 13 sixes read nothing for -- and six_upper's row is
  dropped by the population bar in any case;
* **the finding, which is a refusal**: the readings do not let any of the six
  roles be derived, and the shipped genome is unchanged.  The numbers that
  refuse each role are asserted here, so anything that moves one of them has
  to move this test and say why.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from phene_type.schema.evidence_check import default_verdicts_path, load_wide
from snapshot import snapshot

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT / "tools"
BATCH = "aperture-terminal"

#: the 13 rows that land.  The other three terminals in the probe's
#: table are measured and censused and fall under the acceptance bar,
#: because too many faces state no plane at them: c_upper (38
#: `round`/`pointed` against 34 stated), six_upper (38 against 21) and
#: J_tail (24 against 26).
LANDED = (
    "C_lower_cut_plane_deg",
    "C_upper_cut_plane_deg",
    "S_lower_cut_plane_deg",
    "S_upper_cut_plane_deg",
    "c_lower_cut_plane_deg",
    "parenleft_foot_cut_plane_deg",
    "parenleft_top_cut_plane_deg",
    "parenright_foot_cut_plane_deg",
    "parenright_top_cut_plane_deg",
    "question_hook_cut_plane_deg",
    "question_tail_cut_plane_deg",
    "quoteleft_tip_cut_plane_deg",
    "quoteright_tip_cut_plane_deg",
)

DROPPED = ("c_upper_cut_plane_deg", "six_upper_cut_plane_deg",
           "J_tail_cut_plane_deg")


@pytest.fixture(scope="module")
def wide():
    return load_wide()


@pytest.fixture(scope="module")
def probe():
    sys.path.insert(0, str(TOOLS))
    import measure_aperture_terminal  # noqa: E402

    return measure_aperture_terminal


@pytest.fixture(scope="module")
def blob():
    """The probe's per-face table -- GITIGNORED, so the census tests skip
    without it.  Every load-bearing claim above is asserted against
    `verdicts.json` and `domains.json`, which are tracked."""
    path = default_verdicts_path().with_name("aperture-terminal.json")
    if not path.exists():
        pytest.skip("refdata/wide/aperture-terminal.json not present "
                    "(gitignored; run tools/measure_aperture_terminal.py)")
    return json.loads(path.read_text(encoding="utf-8"))


# ---------------------------------------------------------------------------
# the landing
# ---------------------------------------------------------------------------

def test_ap_the_batch_owns_thirteen_rows_of_the_artifact():
    all_rows = json.loads(default_verdicts_path().read_text(encoding="utf-8"))
    landed = [r for r in all_rows if r.get("batch") == BATCH]
    assert sorted(r["measure"] for r in landed) == sorted(LANDED)
    assert {r["corpus"] for r in landed} == {"wide2"}
    domains = json.loads(default_verdicts_path()
                         .with_name("domains.json").read_text())["measures"]
    for row in landed:
        entry = domains[row["measure"]]
        assert entry["domain"] == "angle"
        assert entry["space"] == "ink"
        assert entry["axis"] == "none"


def test_ap_every_row_is_a_degree_row_over_the_bound_population(wide):
    """No subset rows.  The n's under 72 are faces whose terminal states NO
    PLANE -- `round` or `pointed`, which are readings and not skips -- never a
    population the probe chose."""
    for measure in LANDED:
        row = wide.rows[measure]
        assert row["unit"] == "deg"
        assert "SUBSET-POPULATION" not in row.get("flags", ())
        assert 38 <= row["n"] <= 72, measure


def test_ap_the_three_dropped_rows_are_not_in_the_artifact(wide):
    for measure in DROPPED:
        assert measure not in wide.rows


# ---------------------------------------------------------------------------
# the control rule -- the reason to believe the rows
# ---------------------------------------------------------------------------

def test_ap_the_table_is_the_sixteen_terminals_of_the_six_roles(probe):
    keys = [t[0] for t in probe.TERMINALS]
    roles = {t[0]: t[9] for t in probe.TERMINALS}
    assert sorted(set(roles.values())) == ["bowl", "spine", "tail"]
    snapshot("terminals in the probe table", len(keys))
    snapshot("terminals per role",
             {role: sum(1 for r in roles.values() if r == role)
              for role in sorted(set(roles.values()))})
    # every landed or dropped row comes from the table and nowhere else
    assert set(LANDED) | set(DROPPED) == {f"{k}_cut_plane_deg" for k in keys}


def test_ap_the_twenty_seven_unread_terminals_are_named(probe):
    """A family this probe cannot reach is a finding about the family, so the
    reason is code and not only prose."""
    assert probe.NOT_READ
    joined = " ".join(probe.NOT_READ)
    for name in ("e/end", "s/start", "j/tail.end", "g/ear.end", "link, loop"):
        assert name in joined


def test_ap_the_control_rule_passes_at_every_terminal(probe):
    """The gate the rows rest on.  Both control builds are measured and
    both are compared against what THEIR OWN genome resolves, read off
    api.resolve rather than typed -- and the two genomes disagree at every
    terminal in the table."""
    read, want = probe.controls()
    verdicts = probe.control_verdict(read, want)
    bad = [k for k, v in verdicts.items() if not v["passes"]]
    # The one exception is a SKIP on one build at a row that never lands:
    # the humanist six's open head (it ends where its class ends it, at the
    # frame's top, since 2026-11-23) is no separate ink run in the window,
    # which is the locator's stated guard.  Everything the probe READS is
    # recovered; a misread anywhere, or a skip anywhere else, is red.
    assert bad == ["six_upper"], bad
    assert read["humanist"].get("six_upper") is None    # skipped: no key
    assert read["grotesque"]["six_upper"] == pytest.approx(
        want["grotesque"]["six_upper"], abs=probe.CONTROL_TOL)
    assert "six_upper_cut_plane_deg" in DROPPED
    # the two controls really do disagree everywhere: otherwise the rule is
    # one-sided and proves nothing
    for key, *_ in probe.TERMINALS:
        assert abs(want["grotesque"][key] - want["humanist"][key]) > 10.0, key


# ---------------------------------------------------------------------------
# the finding: a refusal, with its numbers
# ---------------------------------------------------------------------------

def test_ap_no_role_is_derived_and_the_humanist_genome_still_authors_six(
        wide):
    """The genome is unchanged, and the numbers that refuse each role are
    the assertion."""
    from phene_type import api

    genome = api.load_genome(ROOT / "genomes" / "shipped" / "humanist.yaml")
    overlay = genome.terminal_roles
    for role in ("bowl", "spine", "tail", "ear", "link", "loop"):
        assert overlay[role]["shear_reference"] == "perpendicular", role
        assert overlay[role]["angle"] == 14, role
    for role in ("stem", "crossbar", "tittle", "arm", "leg", "spur",
                 "shoulder"):
        assert overlay[role]["shear_reference"] == "auto", role
        assert overlay[role]["angle"] == 0, role


def test_ap_the_spread_is_the_finding(wide):
    """Every landed row's sd is degrees wide.  These are not rows that agree
    on a plane and differ in the last decimal -- they are rows on which the
    population disagrees, which is why all four roles are refused."""
    for measure in LANDED:
        assert wide.rows[measure]["sd"] > 5.0, measure
    # and the one row that DOES agree, over the whole population, is the
    # question mark's tail -- the closest call of the four
    assert wide.rows["question_tail_cut_plane_deg"]["mean"] < 5.0
    assert wide.rows["question_tail_cut_plane_deg"]["sd"] < 8.0


def test_ap_the_population_often_states_no_plane_at_all(blob):
    """The single largest fact in the census: text faces round, taper and
    teardrop these terminals, and a third of all readings state no plane."""
    kinds = blob["census"]
    total = stated = 0
    for per in kinds.values():
        allk = per["all"]
        total += sum(allk.values())
        stated += sum(v for k, v in allk.items()
                      if k not in ("round", "pointed"))
    assert total >= 1000
    # the grotesque class is the one that cuts these terminals flat; the
    # humanist and serif classes state no plane at nearly half their readings.
    snapshot("share of readings that state a plane",
             round(stated / total, 3), tol=1e-3)
    assert 0.58 <= stated / total <= 0.66
