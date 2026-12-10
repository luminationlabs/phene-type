"""The population manifest: which faces the derivation uses, and where.

BOUNDARIES §2 rule 6: no face or set of faces holds a standing its own name
gives it.  The consequence:

    **Exactly one tracked file names a face, and it names them all the same
    way** — the population manifest.  Everywhere else a face is referred to by
    the ROLE a stated selection rule gave it, resolved through the manifest at
    run time -- or, where a tracked artifact has to point at one particular
    face, by the neutral ``id`` the manifest gives it (:func:`face_ids`).

That one tracked file is ``refdata/fonts.yaml``: family, version, licence,
source, digests, the path the file must sit at, the roles it holds and what
its absence would break.  This module hands the rest of the tree the shape it
wants — ``{key: entry}``, one entry per face, no privilege anywhere in it.
``refdata/wide/faces.json`` is a **generated, gitignored cache** of that
shape, for tools that read it as a file (see
:func:`write_face_index`); it is not an authority and it names nothing the
manifest does not.

This module is deliberately dependency-free apart from the manifest reader (no
numpy, no font library), so that the ledger's own gate —
:func:`phene_type.model.observations.references`, which must know every face
name in order to refuse one — can use it on a clean install with no fonts on
disk.

Two kinds of entry, and the difference is licensing, not standing
(the population's proprietary faces are members like any other):

``file``
    a face the repository fetches, read from ``refdata/wide/<file>``.
``drop_in_file``
    a face the cloner supplies, read from ``refdata/<drop_in_file>``, with
    ``drop_in_family`` naming the sub-family when the file is a collection.

Neither is privileged.  A selection rule takes both as candidates, and which
one it lands on is the rule's answer, not a preference.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Mapping

__all__ = [
    "CACHE_NAME",
    "MANIFEST_NAME",
    "COLLISIONS",
    "duplicates",
    "face_classes",
    "face_files",
    "face_ids",
    "face_names",
    "manifest",
    "measure_only_ids",
    "measure_only_keys",
    "manifest_path",
    "write_face_index",
]

#: The manifest's filename.  ``refdata/fonts.yaml``, the only tracked file
#: in the tree that names a face.
MANIFEST_NAME = "fonts.yaml"

#: The generated tag-table cache, under the refdata root's ``wide`` directory.
#: Gitignored.  Written by :func:`write_face_index` and by
#: ``tools/fetch_fonts.py``; read by the batch tools that want a plain JSON
#: index beside the fonts they are measuring.  Never an authority: every field
#: in it is a field of the manifest.
CACHE_NAME = "faces.json"

_WIDE_PREFIX = "refdata/wide/"
_REFDATA_PREFIX = "refdata/"


def manifest_path(refdata: Path | str | None = None) -> Path:
    """Where the manifest is, given a refdata root (or the installed one).

    ``refdata`` is the ``refdata/`` directory of a checkout.  ``None`` falls
    back to :func:`phene_type.fonts.manifest_path`, which resolves the
    installed refdata root — the manifest installs with the wheel because the
    ledger's face-name gate needs it and a wheel carries no fonts.
    """
    if refdata is None:
        from phene_type.fonts import manifest_path as _path
        return _path()
    return Path(refdata) / MANIFEST_NAME


def _entry_dict(entry) -> dict:
    """One :class:`phene_type.fonts.FontEntry` in the tag table's shape.

    ``file`` is the basename for a face under ``refdata/wide/``; the drop-ins
    carry ``drop_in_file`` (their path under ``refdata/``) instead.  The
    sub-family is filled in only for a **collection**, on the manifest's own
    rule: handing a single-face file a family name would be an invitation to
    match on it.
    """
    path = entry.path
    is_wide = path.startswith(_WIDE_PREFIX)
    out: dict = {
        # The TWO AXES, not a class:
        # the crossing is derived where it is needed and stored nowhere.
        "serif": entry.serif,
        "style": entry.style,
        "substyle": entry.substyle,
        "family": entry.family,
        "id": entry.id,
        "file": path[len(_WIDE_PREFIX):] if is_wide else None,
        "flags": list(entry.flags),
        "source": entry.source,
        "batch": entry.batch,
        "roles": list(entry.roles),
        "measure_only": entry.measure_only,
    }
    if not is_wide:
        rest = path[len(_REFDATA_PREFIX):] if path.startswith(
            _REFDATA_PREFIX) else path
        out["drop_in_file"] = rest
        out["drop_in_name"] = entry.family
        if rest.lower().endswith(".ttc"):
            out["drop_in_family"] = entry.family
    if entry.duplicate_of:
        out["duplicate_of"] = entry.duplicate_of
    return out


def manifest(refdata: Path | str | None = None) -> dict:
    """The manifest's tag table as ``{key: entry}``; ``{}`` when it is not
    installed.

    The population, the consensus extras and the drop-ins: every face a
    population tool, the face index or a drop-in reader walks.  A
    ``weight-instance`` (another weight of a population face, pinned from
    its variable master) is not in it -- it is not a face of the population
    or of the consensus map, and a reader that took every non-wide entry for
    a drop-in would measure it as one.  :func:`face_names` still counts
    its names.
    """
    from phene_type import fonts as _fonts

    path = manifest_path(refdata)
    if not path.is_file():
        return {}
    parsed = _fonts.load_manifest(path)
    return {entry.key: _entry_dict(entry) for entry in parsed
            if not entry.is_weight_instance}


def _weight_instance_names(refdata: Path | str | None = None) -> set[str]:
    """The keys and file names of the manifest's weight instances."""
    from phene_type import fonts as _fonts

    path = manifest_path(refdata)
    if not path.is_file():
        return set()
    out: set[str] = set()
    for entry in _fonts.load_manifest(path).weight_instances():
        filename = Path(entry.path).name
        out.update({entry.key, filename, Path(filename).stem})
    return out


#: Manifest names that collide with this project's own vocabulary.  One does:
#: ``Junction`` is a face in the population and also the resolver's junction
#: primitive, used everywhere with no reference to any face.  Nothing in the
#: token separates them, so the gate would either refuse every mention of a
#: junction or let this one face through; it lets the face through and says
#: so.  A name is here only because the word was already the language's,
#: never because a face is wanted in prose.
COLLISIONS = frozenset({"Junction"})


def face_names(refdata: Path | str | None = None) -> tuple[str, ...]:
    """Every name a face answers to — every spelling the manifest gives it.

    Its manifest key, its family, the name a family carries in parentheses
    (a metric-compatible revival records the face it revives that way), and
    its file's name with and without the extension -- the spelling an ignore
    rule or a CI script reaches for.

    Sorted longest-first so that a scanner matching them in order cannot let a
    short name shadow a longer one it is a prefix of.  This is the ledger
    gate's alphabet: naming ANY of these in a row's prose is
    ``ledger-names-a-face``; and it is the face-name gate's
    (``tests/test_face_names.py``) over every file in the tree.
    """
    names: set[str] = set()
    for key, entry in manifest(refdata).items():
        names.add(key)
        for field in ("family", "drop_in_name"):
            value = entry.get(field)
            if value:
                names.add(str(value))
                names.update(alias.strip() for alias
                             in re.findall(r"\(([^)]*)\)", str(value)))
        for field in ("file", "drop_in_file"):
            value = entry.get(field)
            if value:
                filename = Path(str(value)).name
                names.update({filename, Path(filename).stem})
    names |= _weight_instance_names(refdata)
    names.discard("")
    names -= COLLISIONS
    return tuple(sorted(names, key=lambda n: (-len(n), n)))


def face_ids(refdata: Path | str | None = None) -> dict[str, str]:
    """``{face key: neutral id}`` -- how a tracked artifact names a face.

    A face's manifest key is its own name, and the manifest is the one tracked
    file allowed to spell it.  Every other tracked artifact that has to point
    at a particular face -- a verdict row's extreme faces, a drop-in table's
    columns -- writes the face's ``id`` (``face-NN``) instead, and a reader
    that wants the face back looks the id up here.
    """
    return {key: str(entry["id"]) for key, entry in manifest(refdata).items()}


def measure_only_keys(refdata: Path | str | None = None) -> frozenset[str]:
    """The keys of the manifest's MEASURE-ONLY faces.

    A face is measure-only when its licence is not one of
    :data:`phene_type.fonts.OPEN_LICENCES` -- decided by the manifest's
    ``licence:`` field and nothing else, so a new entry under a closed
    licence is covered the moment it is listed.  Such a face is measured like
    any other, and a tool that writes a TRACKED file gives it no value, row,
    column, key or label of its own: it enters only statistics over two or
    more measure-only faces, and an extreme it holds is written as
    :data:`phene_type.fonts.MEASURE_ONLY` (``docs/BOUNDARIES.md`` §3).
    Weight instances are included, since they are faces too.
    """
    from phene_type import fonts as _fonts

    path = manifest_path(refdata)
    if not path.is_file():
        return frozenset()
    return frozenset(entry.key for entry in _fonts.load_manifest(path)
                     if entry.measure_only)


def measure_only_ids(refdata: Path | str | None = None) -> frozenset[str]:
    """The neutral ids (``face-NN``) of :func:`measure_only_keys`' faces."""
    from phene_type import fonts as _fonts

    path = manifest_path(refdata)
    if not path.is_file():
        return frozenset()
    return frozenset(entry.id for entry in _fonts.load_manifest(path)
                     if entry.measure_only)


def duplicates(refdata: Path | str | None = None) -> dict[str, str]:
    """``{key: the key it duplicates}`` — one family under two manifest keys.

    The population holds one family twice: once as a face the repository
    fetches and once as a drop-in of the same design, which is a licensing
    accident rather than two designs.  The manifest states the relation in its
    own ``duplicate_of:`` field, so this reader carries no second face list
    beside it.

    It matters wherever a face gets a vote — a population statistic, a
    clustering — because a family counted twice is a family weighted twice.
    """
    index = manifest(refdata)
    return {key: str(entry["duplicate_of"])
            for key, entry in index.items()
            if entry.get("duplicate_of") and entry["duplicate_of"] in index}


def face_classes(refdata: Path | str | None = None) -> dict[str, str]:
    """``{face key: CLASS}`` — derived from the manifest's own two axes.

    A face declares ``serif:`` and ``style:`` and no class; the crossing is
    :func:`phene_type.model.description.class_of`.
    """
    from phene_type.model.description import class_of

    return {key: class_of(bool(entry["serif"]), str(entry["style"]))
            for key, entry in manifest(refdata).items()}


def face_files(refdata: Path | str = "refdata"
               ) -> dict[str, tuple[Path, str | None]]:
    """``{face key: (path, sub-family or None)}`` for every face with a file.

    Paths are resolved against *refdata*, whether the face is fetched or
    dropped in; a face the manifest records no file for is simply absent from
    the mapping, and a caller that needs it says so itself.
    """
    root = Path(refdata)
    out: dict[str, tuple[Path, str | None]] = {}
    for key, entry in manifest(root).items():
        if entry.get("file"):
            out[key] = (root / "wide" / str(entry["file"]), None)
        elif entry.get("drop_in_file"):
            out[key] = (root / str(entry["drop_in_file"]),
                        entry.get("drop_in_family") or None)
    return out


# ---------------------------------------------------------------------------
# the generated cache
# ---------------------------------------------------------------------------

#: The fields the cache carries.  The manifest's tag columns and nothing else:
#: no digest, no licence, no URL, because a tool that wants those wants the
#: manifest and should read it.
_CACHE_FIELDS = ("batch", "drop_in_family", "drop_in_file",
                 "drop_in_name", "family", "file", "flags", "serif",
                 "source", "style", "substyle")


def face_index(refdata: Path | str = "refdata") -> dict:
    """The tag table :func:`write_face_index` writes, as a mapping."""
    index = manifest(refdata)
    return {key: {field: entry[field]
                  for field in _CACHE_FIELDS if field in entry}
            for key, entry in sorted(index.items())}


def write_face_index(refdata: Path | str = "refdata") -> Path:
    """(Re)write ``refdata/wide/faces.json`` from the manifest.

    A **cache**, gitignored (BOUNDARIES §3 and .gitignore's rule 1 note): the
    batch tools measure a directory of fonts and want a plain JSON index
    beside them, and this is that index, generated so that it cannot disagree
    with the manifest.  ``tools/fetch_fonts.py`` writes it after a fetch, and
    any caller may write it again; nothing reads it as an authority.
    """
    root = Path(refdata)
    path = root / "wide" / CACHE_NAME
    path.parent.mkdir(parents=True, exist_ok=True)
    payload: Mapping[str, object] = face_index(root)
    path.write_text(json.dumps(payload, indent=1, sort_keys=True) + "\n",
                    encoding="utf-8")
    return path
