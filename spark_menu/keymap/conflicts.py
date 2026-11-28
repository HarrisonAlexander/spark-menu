"""Shortcut clashes: existing ones (for badges) and ones a change would cause. No GTK."""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Optional

from .accel import normalize

if TYPE_CHECKING:
    from .model import Entry


@dataclass(frozen=True)
class Clash:
    kind: str        # "forge" (warn), "locked" (refuse) or "editable" (offer take-over)
    other: "Entry"
    accel: str       # the combo as the user gave it


@dataclass(frozen=True)
class SaveCheck:
    blocked: tuple[Clash, ...]
    warnings: tuple[Clash, ...]
    takeovers: tuple[Clash, ...]


def _combos(entry: "Entry") -> set[str]:
    return {n for n in (normalize(a) for a in entry.accels) if n}


def find_conflicts(entries: list["Entry"]) -> dict[tuple[str, str, str], tuple[str, ...]]:
    owners: dict[str, list["Entry"]] = {}
    for entry in entries:
        for combo in _combos(entry):
            owners.setdefault(combo, []).append(entry)
    found: dict[tuple[str, str, str], list[str]] = {}
    for group in owners.values():
        if len(group) < 2:
            continue
        for entry in group:
            others = found.setdefault(entry.ident, [])
            for other in group:
                if other.ident != entry.ident and other.description not in others:
                    others.append(other.description)
    return {ident: tuple(names) for ident, names in found.items()}


def mark_conflicts(entries: list["Entry"]) -> list["Entry"]:
    found = find_conflicts(entries)
    return [replace(e, clashes=found.get(e.ident, ())) for e in entries]


def check(entries: list["Entry"], entry: Optional["Entry"], accel: str) -> list[Clash]:
    """Who else uses `accel`. `entry` is the shortcut being edited (None when adding)."""
    target = normalize(accel)
    clashes = []
    for other in entries:
        if entry is not None and other.ident == entry.ident:
            continue
        if not target or target not in _combos(other):
            continue
        if other.source == "forge":
            kind = "forge"
        elif other.lock is not None:
            kind = "locked"
        else:
            kind = "editable"
        clashes.append(Clash(kind, other, accel))
    return clashes


def check_all(entries: list["Entry"], entry: Optional["Entry"], accels: list[str]) -> SaveCheck:
    """Clashes for the combos `entry` would gain (combos it already has are skipped)."""
    have = _combos(entry) if entry is not None else set()
    clashes = [c for a in accels if normalize(a) not in have for c in check(entries, entry, a)]
    return SaveCheck(
        blocked=tuple(c for c in clashes if c.kind == "locked"),
        warnings=tuple(c for c in clashes if c.kind == "forge"),
        takeovers=tuple(c for c in clashes if c.kind == "editable"),
    )
