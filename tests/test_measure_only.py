"""The measure-only gate: no tracked file ties a value or a name to one
measure-only face.

``docs/BOUNDARIES.md`` §3, the rule of 2026-12-09.  A face is MEASURE-ONLY
when its manifest ``licence:`` is not one of
:data:`phene_type.fonts.OPEN_LICENCES`; it is measured like any other, and
it enters the tracked tree only through statistics over sets that hold two
or more measure-only faces.  It gets no value, row, column, key, label or
path of its own -- by id, by role or by alias -- and a field that names an
extreme it holds reads ``measure-only``.

Everything here is driven by the manifest's licence field, so a new entry
under a closed licence is covered the moment it is listed:

* no file git would publish, bar the manifest and the CI workflow (which
  tells ``fonts check`` which faces a runner cannot have), spells a
  measure-only face's id;
* no role the selection rule hands out resolves to a measure-only face (a
  role-keyed table such as ``refdata/metrics/calibration.json`` would then
  carry that face's readings under the role's name);
* every set a published statistic is taken over -- the population, each of
  its classes at both grains, the drop-in group -- holds no measure-only face
  or two or more of them;
* the aliases under which per-face readings of the drop-in group were once
  written in prose ("ref A", "design A", the ordered triples) do not come
  back.  :data:`ALIASES` is the reviewed list.
"""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

import pytest

from phene_type.fonts import MEASURE_ONLY, OPEN_LICENCES, load_manifest
from phene_type.model.population import measure_only_ids, measure_only_keys

REPO = Path(__file__).resolve().parents[1]
REFDATA = REPO / "refdata"
MANIFEST = load_manifest(REFDATA / "fonts.yaml")

#: The files allowed to spell a measure-only face's id: the manifest, which
#: names every face, and the CI workflow's ``--expect-absent`` list.
ID_ALLOWED = {"refdata/fonts.yaml", ".github/workflows/ci.yml"}

#: Suffixes that hold no text.
_BINARY = {".png", ".jpg", ".pyc", ".ttf", ".otf", ".ttc", ".woff", ".woff2",
           ".pdf", ".gif", ".ico"}

#: Prose aliases for one measure-only face, or for the per-face readings of
#: the v1 fit set (the manifest's drop-in group), as they were written before
#: 2026-12-09.  Each entry is (pattern, what it caught).  A hit is a per-face
#: reading written under another name; restate it as a statistic over the
#: group, or drop it.  Reviewed: every pattern matched only per-face content
#: when the gate was written, and matches nothing now.
ALIASES: tuple[tuple[str, str], ...] = (
    (r"\bref [AB]\b", "a v1 fit-set face by letter"),
    (r"\brefs A(?:,| and|–|-)\s*B\b", "the v1 measure-only pair by letter"),
    (r"\bdesign A\b", "the measure-only spacing design by letter"),
    (r"\bthe clone design's\b", "a reading of the measure-only design"),
    (r"\b0\.773\s*[,/]\s*0\.798\b", "an ordered v1 corner triple"),
    (r"\b0\.468\s*[,/]\s*0\.388\b", "an ordered v1 waist triple"),
    (r"\b1\.350\s*[,/]\s*1\.326\b", "an ordered v1 crossing triple"),
    (r"\b1\.144\s*[,/]\s*1\.155\b", "an ordered v1 spring triple"),
    (r"\b1\.380\s*/\s*1\.372\b", "an ordered v1 tittle triple"),
    (r"\b0\.0056\s*[,/]\s*0\.0008\b", "an ordered v1 symmetry triple"),
    (r"\b194\s*/\s*201\s*/\s*190\b", "ordered v1 cap stems"),
    (r"\b17\.8\s*/\s*16\.0\b", "an ordered v1 inflection triple"),
    (r"\b0\.80\s*/\s*0\.84\s*/\s*0\.88\b", "ordered v1 o contrasts"),
    (r"\b0\.523\s*/\s*0\.467\b", "a v1 verification triple"),
    (r"\b0\.197-0\.754\b", "one v1 face's counter box"),
    (r"\b0\.9627\b|\b0\.3197\b|\b0\.3284\b|\b1\.0794\b",
     "a measure-only column of the v1 fit tables"),
    (r"\b556 for its two\b|\b556 and 591\b", "per-design stem pitches"),
    (r"−227u|-227u", "a measure-only design's kern"),
    (r"\b0\.(?:1379|8503|0394|2898|4236|9186)\s*/", "an ordered v1 probe triple"),
)


def _published() -> list[str]:
    """Every file git would publish: tracked, or untracked and not ignored."""
    out = subprocess.run(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
        cwd=REPO, capture_output=True, check=True).stdout
    return sorted({p for p in out.decode().split("\0")
                   if p and (REPO / p).is_file()
                   and Path(p).suffix.lower() not in _BINARY})


def _text(rel: str) -> str:
    try:
        return (REPO / rel).read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return ""


def test_the_measure_only_set_is_the_manifest_licence_field():
    """Measure-only is decided by the licence and nothing else."""
    for entry in MANIFEST:
        assert entry.measure_only == (entry.licence not in OPEN_LICENCES), \
            entry.id
    assert measure_only_ids(REFDATA) == {e.id for e in MANIFEST
                                         if e.measure_only}
    assert MEASURE_ONLY == "measure-only"


def test_no_published_file_spells_a_measure_only_id():
    hidden = sorted(measure_only_ids(REFDATA))
    if not hidden:
        pytest.skip("the manifest lists no measure-only face")
    pattern = re.compile("|".join(re.escape(h) + r"(?![0-9])" for h in hidden))
    me = str(Path(__file__).relative_to(REPO))
    hits = []
    for rel in _published():
        if rel in ID_ALLOWED or rel == me:
            continue
        for number, line in enumerate(_text(rel).splitlines(), 1):
            if pattern.search(line):
                hits.append(f"{rel}:{number}: {line.strip()[:100]}")
    assert not hits, ("a measure-only face's id in a published file "
                      "(docs/BOUNDARIES.md §3):\n  " + "\n  ".join(hits[:40]))


def test_no_published_file_writes_a_per_face_alias():
    me = str(Path(__file__).relative_to(REPO))
    compiled = [(re.compile(p), why) for p, why in ALIASES]
    hits = []
    for rel in _published():
        if rel == me or rel == "refdata/fonts.yaml" or rel.endswith(".json"):
            continue        # a JSON table is held to the id and group checks
        text = _text(rel)
        for number, line in enumerate(text.splitlines(), 1):
            for pattern, why in compiled:
                if pattern.search(line):
                    hits.append(f"{rel}:{number}: {why}: {line.strip()[:90]}")
    assert not hits, ("a per-face reading of a measure-only face under an "
                      "alias (docs/BOUNDARIES.md §3):\n  "
                      + "\n  ".join(hits[:40]))


def test_every_published_statistic_holds_none_or_several_measure_only_faces():
    """A statistic over a set with exactly one measure-only face, beside open
    faces whose readings anyone can take, would give that face's reading
    back.  Every set the tree publishes a statistic over is checked."""
    groups: dict[str, list] = {}
    population = [e for e in MANIFEST if e.is_population]
    groups["the population"] = population
    for entry in population:
        groups.setdefault(f"class {entry.style_class}", []).append(entry)
        split = (f"sans/{entry.style}" if not entry.serif
                 else f"serif/{entry.style}")
        groups.setdefault(f"split class {split}", []).append(entry)
    groups["the drop-in group"] = [e for e in MANIFEST if e.is_drop_in]
    bad = {name: sum(e.measure_only for e in members)
           for name, members in groups.items()
           if sum(e.measure_only for e in members) == 1}
    assert not bad, f"a statistic would single out a measure-only face: {bad}"


def test_no_selection_role_resolves_to_a_measure_only_face():
    cache = REFDATA / "wide" / "subsets.json"
    if not cache.exists():
        pytest.skip("no subset cache (tools/select_subset.py writes it)")
    hidden = measure_only_keys(REFDATA)
    landed = {}
    for name, subset in json.loads(cache.read_text())["subsets"].items():
        for role, entry in (subset.get("roles") or {}).items():
            if entry.get("face") in hidden:
                landed[f"{name}/{role}"] = MEASURE_ONLY
    assert not landed, (
        "a selection role landed on a measure-only face; every role-keyed "
        f"table would publish its readings: {sorted(landed)}")
