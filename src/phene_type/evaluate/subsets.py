"""The reference-subset selection rule (EVALUATION-POPULATION §2.1,
BOUNDARIES §2 rule 6).

The charter's rule is that no face carries weight because somebody likes it:
where a small set is wanted — a fit target, a per-class band, a reproduction
guard's columns, a cheap proxy for a full-population score — it is **selected
in the style-space embedding**, by a stated rule with a stated k and a stated
seed, and it may land on any faces at all.

This module is that rule, as a **library function every consumer calls at run
time**: the probe guards' ``--check``, TEST-PLAN §a/§b/§c, and
``tools/select_subset.py``'s CLI.  Its output is never an authority on disk.
The CLI may cache it (``refdata/wide/subsets.json``, gitignored) so a reader
can see what the rule chose, but a missing cache is transparent — every caller
recomputes.

The rule
--------
**k-medoids (PAM: BUILD then SWAP) on Euclidean distance over the face rows of
the style-space embedding.**  A medoid is a real face, not a centroid, which
is the whole reason for k-medoids here: the subset has to be openable as a
font file.

The rows are the embedding's ``scores`` block — each face's coordinates on the
retained rotated factors ``tools/style_space.py`` extracts from the faces ×
properties matrix.  That block *is* the matrix's row space in the only form
the artifact carries, and it is the right one to cluster in: the raw columns
are hundreds of correlated probes of a handful of underlying dimensions, so a
distance over them counts the well-probed dimensions many times over.

Two subsets, one rule
---------------------
The same k-medoids at two scopes, and the scope is the only difference:

``class-1``
    k = 1 **within each style class** of the manifest — four faces.  The
    **replication set**: every probe tool's reproduction guard measures its
    published columns on it, and TEST-PLAN §a/§b/§c score against it.  With
    k = 1 the medoid is ``argmin_i Σ_j d(i, j)`` over the class, so neither
    BUILD order nor SWAP nor the seed can reach the answer.
``span-8``
    k = 8 over the **whole** candidate list.  The comparison set: one medoid
    per direction the population demonstrably has.

Why per-class medoids and not "the face nearest each class centroid": both
give a real face, but a centroid is a point no face occupies and is pulled by
the class's outliers, so "nearest the centroid" can hand back a face near an
artifact of the mean and far from most of its class-mates.  The medoid
minimizes the **total distance to the class's own members**, which is the
property a replication set wants.  It is also the rule ``span-8`` already
runs, so there is one rule, implemented once, whose determinism is argued
once.

Roles, not names
----------------
The rule's answer is published as ROLES — ``grotesque-representative``,
``serif-representative``, ``fit-set-3`` — and a role is what the rest of the
tree is allowed to say.  Which face a role resolves to is the manifest's
business and the rule's answer, and it may be any face in the population,
including one of the two proprietary drop-ins: there is **no exclusion by
name** in either direction.

Candidates
----------
Every face the embedding scores that the manifest gives the ``population``
role — :func:`phene_type.fonts.population_faces`, the one place in the tree
that answers "which faces is this over".  There is
no exclusion by name in either direction, and the role already settles what a
duplicate-of relation would: one family under two manifest keys holds the role
once.  Because candidacy is the *population's* property and not the machine's,
a missing font file raises :class:`MissingFaces` naming what to fetch or drop
in — never a silently smaller candidate list, because dropping a face would
change the answer and a subset that depends on what happens to be on disk is
not a stated rule.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping, Sequence

import numpy as np

from phene_type.model.population import (
    face_classes, face_files, manifest_path)

__all__ = [
    "CACHE_NAME",
    "EMBEDDING_NAME",
    "MissingEmbedding",
    "MissingFaces",
    "RULES",
    "REPLICATION_SUBSET",
    "SubsetRule",
    "kmedoids",
    "load_embedding",
    "reference_roles",
    "roles_for",
    "select",
    "role_stem",
    "select_per_class",
    "select_subset",
]

#: The per-face embedding this rule clusters in.  A raw reference artifact:
#: BOUNDARIES §3 keeps it out of version control, and ``tools/style_space.py``
#: regenerates it from the population's font files.
EMBEDDING_NAME = "style-space.json"
#: Where the CLI caches the rule's answer.  Gitignored, never an authority.
CACHE_NAME = "subsets.json"


class MissingEmbedding(FileNotFoundError):
    """The style-space embedding is not on disk (a clean clone has none)."""


class MissingFaces(FileNotFoundError):
    """The population's own font files are not all present."""


@dataclass(frozen=True)
class SubsetRule:
    """One named subset: its scope, its k, its seed and why that k."""

    name: str
    scope: str                  # "per-class" | "population"
    k: int
    seed: int
    why_k: str
    purpose: str


#: Why k = 8 — Horn's parallel analysis retains 8 factors.
_SPAN_WHY = (
    "Horn's parallel analysis in the embedding retains 8 factors (k_horn = "
    "8): eigenvalue 8 is 6.809 against a 95th-percentile null of 6.645, and "
    "eigenvalue 9 is 6.385 against 6.461, so the ninth direction is noise. "
    "k = 8 puts one real face at the medoid of each direction the population "
    "demonstrably has — the smallest subset that cannot merge two of its own "
    "dimensions."
)
#: Why k = 1 per class.
_CLASS_WHY = (
    "k = 1 per style class. The replication set exists to stand for the "
    "population when a probe cannot afford all of it, and the coarsest "
    "structure the population has that a reader can name is its four style "
    "classes. One medoid per class is the smallest set that puts a real face "
    "inside every one of them, and it cannot leave a class unrepresented the "
    "way a global k = 4 could. With k = 1 the medoid is argmin_i sum_j "
    "d(i, j) over the class, so the answer needs neither BUILD order, nor "
    "SWAP, nor a seed."
)

RULES: Mapping[str, SubsetRule] = {
    "class-1": SubsetRule(
        "class-1", "per-class", 1, 0, _CLASS_WHY,
        "the replication set: every probe tool's reproduction guard measures "
        "its published columns on these roles, and TEST-PLAN §a/§b/§c score "
        "against them as a labelled fit test."),
    "span-8": SubsetRule(
        "span-8", "population", 8, 0, _SPAN_WHY,
        "the comparison set: a cheap proxy for a full-population score, one "
        "medoid per retained factor."),
}

#: The subset every reproduction guard and TEST-PLAN §a/§b/§c read.
REPLICATION_SUBSET = "class-1"


# ---------------------------------------------------------------------------
# the embedding
# ---------------------------------------------------------------------------

def embedding_path(refdata: Path | str = "refdata") -> Path:
    return Path(refdata) / "wide" / EMBEDDING_NAME


def load_embedding(refdata: Path | str = "refdata"
                   ) -> tuple[list[str], np.ndarray, dict]:
    """Candidate face keys, their embedding rows, and the provenance to record.

    Raises :class:`MissingEmbedding` naming the regeneration command when the
    embedding is absent — it is a per-face artifact, not version-controlled,
    so a clean clone has to run the probes first — and :class:`MissingFaces`
    naming what to fetch or drop in when a candidate's font file is missing.
    """
    path = embedding_path(refdata)
    if not path.is_file():
        raise MissingEmbedding(
            f"{path} not present (per-face raw artifact, not "
            f"version-controlled — regenerate with tools/style_space.py "
            f"after fetching the population)")
    blob = json.loads(path.read_text(encoding="utf-8"))
    # Membership is the manifest's `population` role, read through the one
    # function that answers "which faces is this over" for the whole tree
    # Candidacy is therefore the population's
    # own property: no exclusion by name in either direction, and a face that
    # is not on this machine is an ERROR naming what to fetch or drop in,
    # never a silently smaller candidate list.
    from phene_type.fonts import load_manifest, population_faces

    try:
        present = population_faces(load_manifest(manifest_path(refdata)))
    except FileNotFoundError as absent:
        raise MissingFaces(str(absent)) from None

    scored = blob["scores"]
    keys = sorted(key for key, _klass, _path, _family in present
                  if key in scored)
    if not keys:
        raise MissingFaces(
            f"{refdata}: no population face is scored by the embedding")
    rows = np.array([blob["scores"][key] for key in keys], dtype=np.float64)
    provenance = {
        "embedding": f"refdata/wide/{EMBEDDING_NAME}",
        "embedding_corpus": blob.get("corpus"),
        "n_factors": int(blob.get("k_retained", rows.shape[1])),
        "k_horn": blob.get("k_horn"),
        "eigenvalues_head": [round(float(v), 4)
                             for v in blob.get("eigenvalues", [])[:10]],
        "parallel_analysis_95_head": [
            round(float(v), 4)
            for v in blob.get("parallel_analysis_95", [])[:10]],
        "variance_explained_cumulative": blob.get(
            "variance_explained_cumulative"),
        "n_faces_scored": len(blob["scores"]),
        "n_candidates": len(keys),
    }
    return keys, rows, provenance


# ---------------------------------------------------------------------------
# k-medoids
# ---------------------------------------------------------------------------

def kmedoids(distance: np.ndarray, k: int, *, seed: int = 0
             ) -> tuple[list[int], float, int]:
    """PAM over a precomputed distance matrix: ``(medoids, cost, swaps)``.

    ``cost`` is the total distance from every point to its nearest medoid —
    the quantity BUILD and SWAP both minimize.  The returned medoid indices
    are sorted, so the answer does not depend on the order they were found in.

    The seed is used **only** to break ties between equally good BUILD starts,
    which is why the same seed and the same k always give the same faces: a
    tie in float distance over a real population is vanishingly rare, and when
    one happens the record still says which draw produced the subset.
    """
    n = distance.shape[0]
    if not 1 <= k <= n:
        raise ValueError(f"k must be in 1..{n}, got {k}")
    rng = np.random.default_rng(seed)

    totals = distance.sum(axis=1)
    medoids = [_argmin_tie(totals, rng)]
    nearest = distance[medoids[0]].copy()
    while len(medoids) < k:
        gains = np.maximum(nearest[None, :] - distance, 0.0).sum(axis=1)
        gains[medoids] = -np.inf
        pick = _argmax_tie(gains, rng)
        medoids.append(int(pick))
        nearest = np.minimum(nearest, distance[pick])

    swaps = 0
    cost = float(nearest.sum())
    while True:
        best = (0.0, -1, -1)
        for mi, m in enumerate(medoids):
            others = [x for x in medoids if x != m]
            base = distance[others].min(axis=0) if others else \
                np.full(n, np.inf)
            for h in range(n):
                if h in medoids:
                    continue
                new_cost = float(np.minimum(base, distance[h]).sum())
                gain = cost - new_cost
                if gain > best[0] + 1e-12:
                    best = (gain, mi, h)
        if best[1] < 0:
            break
        medoids[best[1]] = best[2]
        cost -= best[0]
        swaps += 1
    medoids = sorted(int(m) for m in medoids)
    nearest = distance[medoids].min(axis=0)
    return medoids, float(nearest.sum()), swaps


def _argmin_tie(values: np.ndarray, rng: np.random.Generator) -> int:
    ties = np.flatnonzero(values <= values.min() + 1e-12)
    return int(ties[0] if ties.size == 1 else ties[rng.integers(ties.size)])


def _argmax_tie(values: np.ndarray, rng: np.random.Generator) -> int:
    ties = np.flatnonzero(values >= values.max() - 1e-12)
    return int(ties[0] if ties.size == 1 else ties[rng.integers(ties.size)])


# ---------------------------------------------------------------------------
# the two scopes
# ---------------------------------------------------------------------------

def select(keys: Sequence[str], rows: np.ndarray, k: int, seed: int) -> dict:
    """Run the rule over the whole candidate list."""
    distance = np.linalg.norm(rows[:, None, :] - rows[None, :, :], axis=2)
    medoids, cost, swaps = kmedoids(distance, k, seed=seed)
    assignment = distance[medoids].argmin(axis=0)
    clusters: dict[str, list[str]] = {}
    for i, key in enumerate(keys):
        clusters.setdefault(keys[medoids[int(assignment[i])]], []).append(key)
    return {
        "faces": [keys[m] for m in medoids],
        "total_cost": round(cost, 6),
        "mean_distance_to_medoid": round(cost / len(keys), 6),
        "max_distance_to_medoid": round(
            float(distance[medoids].min(axis=0).max()), 6),
        "swaps": swaps,
        "cluster_sizes": {key: len(members)
                          for key, members in sorted(clusters.items())},
    }


def select_per_class(keys: Sequence[str], rows: np.ndarray,
                     classes: Mapping[str, str], k: int = 1,
                     seed: int = 0) -> dict:
    """The same rule, run once **inside each style class**.

    Returns the chosen faces and, for each, the distances that chose it: the
    total and mean distance to its own class-mates (the quantity the medoid
    minimizes), the furthest class-mate, and the runner-up with its total —
    which is what says how close the choice was.
    """
    by_class: dict[str, list[int]] = {}
    for i, key in enumerate(keys):
        by_class.setdefault(classes[key], []).append(i)

    faces: list[str] = []
    members: list[dict] = []
    for klass in sorted(by_class):
        idx = by_class[klass]
        sub = rows[idx]
        distance = np.linalg.norm(sub[:, None, :] - sub[None, :, :], axis=2)
        medoids, _cost, swaps = kmedoids(distance, k, seed=seed)
        totals = distance.sum(axis=1)
        n = len(idx)
        for m in medoids:
            key = keys[idx[m]]
            faces.append(key)
            members.append({
                "face": key,
                "class": klass,
                "n_class": n,
                "total_distance_to_class": round(float(totals[m]), 6),
                "mean_distance_to_class": round(
                    float(totals[m] / (n - 1)) if n > 1 else 0.0, 6),
                "max_distance_to_class": round(float(distance[m].max()), 6),
                "runner_up": (keys[idx[int(np.argsort(totals)[1])]]
                              if n > 1 else None),
                "runner_up_total_distance": (
                    round(float(np.sort(totals)[1]), 6) if n > 1 else None),
                "swaps": swaps,
            })
    order = sorted(range(len(faces)), key=lambda i: faces[i])
    return {
        "faces": [faces[i] for i in order],
        "members": [members[i] for i in order],
        "class_sizes": {klass: len(idx)
                        for klass, idx in sorted(by_class.items())},
    }


# ---------------------------------------------------------------------------
# roles
# ---------------------------------------------------------------------------

def role_stem(style_class: str) -> str:
    """The role name for a class key — the class, spelled for a role.

    A CLASS KEY carries one slot per axis its grain resolves
    (``sans/grotesque``, ``serif``); a ROLE is a name a file and a report
    carry, so it takes the slot that identifies the class and no other:

    ==================  ==========
    class key           role stem
    ==================  ==========
    ``sans/grotesque``  grotesque
    ``sans/humanist``   humanist
    ``sans/geometric``  geometric
    ``serif``           serif
    ``serif/slab``      serif-slab
    ==================  ==========

    One slot is enough: a sans role is not ambiguous without its axis —
    ``grotesque`` names a sans style and nothing else — and the pooled serif
    class is the serif axis itself.  The ``serif/slab`` row shows what a role
    becomes on the day the split-serif grain is adopted, which is the one case
    where a role would need both slots.
    """
    axis, slash, style = style_class.partition("/")
    if not slash:
        return axis
    return style if axis == "sans" else f"{axis}-{style}"


def roles_for(faces: Sequence[str], scope: str,
              classes: Mapping[str, str] | None = None,
              refdata: Path | str = "refdata") -> list[str]:
    """The ROLE each chosen face plays, in the record's own order.

    A role is what the rest of the tree is allowed to say.  ``per-class``
    roles name the class the medoid represents (through :func:`role_stem`);
    ``population`` roles number the medoids of the retained factors.
    """
    if scope == "per-class":
        if classes is None:
            classes = face_classes(refdata)
        seen: dict[str, int] = {}
        out = []
        for face in faces:
            klass = role_stem(classes[face])
            seen[klass] = seen.get(klass, 0) + 1
            out.append(f"{klass}-representative"
                       + (f"-{seen[klass]}" if seen[klass] > 1 else ""))
        return out
    return [f"fit-set-{i + 1}" for i in range(len(faces))]


def select_subset(name: str = REPLICATION_SUBSET,
                  refdata: Path | str = "refdata") -> dict:
    """Run the named rule over the population and describe its answer.

    The full record: the rule, its scope, k, seed, why that k, the candidate
    count, and per role the face it landed on, that face's file, its class and
    the distances that chose it.
    """
    try:
        rule = RULES[name]
    except KeyError:                                   # pragma: no cover
        raise KeyError(f"no selection rule named {name!r}; "
                       f"have {sorted(RULES)}") from None
    keys, rows, provenance = load_embedding(refdata)
    classes = face_classes(refdata)
    if rule.scope == "per-class":
        result = select_per_class(keys, rows, classes, rule.k, rule.seed)
    else:
        result = select(keys, rows, rule.k, rule.seed)
    roles = roles_for(result["faces"], rule.scope, classes, refdata)
    for role, member in zip(roles, result.get("members", [])):
        member["role"] = role
    files = face_files(refdata)
    described = {}
    for role, face in zip(roles, result["faces"]):
        path, family = files[face]
        described[role] = {
            "face": face,
            "path": str(Path(path).relative_to(Path(refdata))),
            "class": classes.get(face),
            "family": family,
        }
    return {
        "name": rule.name, "scope": rule.scope, "k": rule.k,
        "seed": rule.seed, "why_k": rule.why_k, "purpose": rule.purpose,
        "n_candidates": len(keys), "provenance": provenance,
        "roles": described, **result,
    }


def reference_roles(name: str = REPLICATION_SUBSET,
                    refdata: Path | str = "refdata", *,
                    present_only: bool = True
                    ) -> list[tuple[str, Path, str, str | None]]:
    """``[(role, path, style class, sub-family)]`` for a subset's faces.

    The seam every consumer uses: it names no face, it asks for a subset and
    the rule answers.  ``present_only`` drops a role whose file is not on this
    machine, so a caller with a partial population gets fewer columns and says
    so, rather than crashing.
    """
    record = select_subset(name, refdata)
    out: list[tuple[str, Path, str, str | None]] = []
    for role, member in record["roles"].items():
        path = Path(refdata) / member["path"]
        if present_only and not path.exists():
            continue
        out.append((role, path, member.get("class") or "?",
                    member.get("family")))
    return out
