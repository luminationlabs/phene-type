"""The eye check that can fail (tools/specimen_signoff.py).

Every shipped build tier 2 records must carry a person's sign-off on the
outlines it ships: the charstring digest the owner last looked at on a sheet
and signed, in ``tests/fixtures/specimen-signoff.json``, must be the tracked
one in ``tests/fixtures/build-digests.json`` (which the runner's stage (f)
verifies against the tree).  Any outline change to a shipped build therefore
leaves the release red until someone has looked at the new sheet.  It exists
because on 2026-09-27 both tier gates rose on a cap U that read as a V, and
nobody looked (d8e2bfa; TEST-PLAN, the eye check).

Fixtures only, no font and no build: a release check.
"""
from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

pytestmark = pytest.mark.release

REPO = Path(__file__).resolve().parents[1]


def _tool():
    spec = importlib.util.spec_from_file_location(
        "specimen_signoff", REPO / "tools" / "specimen_signoff.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_every_shipped_build_is_signed_off_on_its_current_outlines():
    missing = _tool().unsigned()
    assert not missing, (
        "shipped build(s) whose outlines no one has signed off: "
        + "; ".join(f"{pair} ({why})" for pair, why in missing)
        + ".  Write the sheets (python tools/specimen_signoff.py), look at "
          "them, and sign (--sign GENOME/RENDERER --by NAME).")


def test_the_check_covers_exactly_the_pairs_tier_2_records():
    """Scope is structural: the day a serif genome ships and tier 2 records
    it, the sign-off covers it with no edit to the tool."""
    gates = json.loads((REPO / "tests" / "fixtures" / "population-gates.json")
                       .read_text(encoding="utf-8"))
    assert _tool().pairs() == sorted(gates["tier2"]["pairs"])


def test_a_signature_names_a_person_and_a_date():
    record = _tool().load_signoff()
    for pair, entry in record.get("builds", {}).items():
        assert entry.get("signed_by"), pair
        assert entry.get("date"), pair
        assert len(entry.get("whole", "")) == 64, pair
