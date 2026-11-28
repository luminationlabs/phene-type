"""Snapshot compare: a moved number is a diff to review, not a failure.

A test that freezes an exact published number records today's value and
WARNS on drift.  It does not fail.  The population bands --
``tests/test_population_gates.py``, ``tests/test_skeleton_eval.py`` and the
other band gates -- remain the failing quality bar, and nothing here touches
them.

Usage::

    from snapshot import snapshot

    snapshot("exclam bar foot ratio", foot / frame.x_height)

Values live in ``tests/fixtures/snapshots.json``, nested by test module and
name.  A missing key is recorded and warned about once.  Refresh a drifted
value by re-running the tests with ``PHENE_UPDATE_SNAPSHOTS=1`` in the
environment and reviewing the resulting diff to that file.
"""

from __future__ import annotations

import inspect
import json
import os
import warnings
from pathlib import Path

PATH = Path(__file__).resolve().parent / "fixtures" / "snapshots.json"

#: Relative tolerance for floats when the caller states none.
DEFAULT_FLOAT_TOL = 1e-9

REFRESH = "re-run with PHENE_UPDATE_SNAPSHOTS=1 and review the diff"


def _plain(value):
    """JSON-comparable form: tuples and sets become lists."""
    if isinstance(value, (list, tuple)):
        return [_plain(v) for v in value]
    if isinstance(value, (set, frozenset)):
        return sorted(_plain(v) for v in value)
    if isinstance(value, dict):
        return {str(k): _plain(v) for k, v in sorted(value.items())}
    return value


def _same(old, new, tol) -> bool:
    if isinstance(old, bool) or isinstance(new, bool):
        return old == new
    if isinstance(old, (int, float)) and isinstance(new, (int, float)):
        if tol is None and isinstance(old, int) and isinstance(new, int):
            return old == new
        scale = tol if tol is not None else DEFAULT_FLOAT_TOL * max(1.0, abs(old))
        return abs(float(old) - float(new)) <= scale
    if isinstance(old, list) and isinstance(new, list):
        return len(old) == len(new) and all(
            _same(a, b, tol) for a, b in zip(old, new))
    if isinstance(old, dict) and isinstance(new, dict):
        return set(old) == set(new) and all(
            _same(old[k], new[k], tol) for k in old)
    return old == new


def _load() -> dict:
    if not PATH.is_file():
        return {}
    return json.loads(PATH.read_text(encoding="utf-8"))


def _store(data: dict) -> None:
    PATH.parent.mkdir(parents=True, exist_ok=True)
    PATH.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n",
                    encoding="utf-8")


def snapshot(name: str, value, *, tol=None):
    """Compare *value* against the recorded snapshot; warn, never fail."""
    module = Path(inspect.stack()[1].filename).stem
    new = _plain(value)
    data = _load()
    update = os.environ.get("PHENE_UPDATE_SNAPSHOTS") == "1"
    recorded = data.get(module, {})
    if name not in recorded or update:
        if name in recorded and _same(recorded[name], new, tol):
            return value
        data.setdefault(module, {})[name] = new
        _store(data)
        if not update:
            warnings.warn(f"new snapshot recorded: {module}/{name} = {new!r}",
                          UserWarning, stacklevel=2)
        return value
    old = recorded[name]
    if not _same(old, new, tol):
        warnings.warn(
            f"snapshot moved: {module}/{name} was {old!r}, now {new!r} "
            f"-- a moved snapshot is a diff to review, not a failure; "
            f"{REFRESH}", UserWarning, stacklevel=2)
    return value
