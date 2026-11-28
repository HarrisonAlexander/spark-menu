"""Search across every action in the launcher tree. No GTK, no Gio."""

from __future__ import annotations

from typing import Optional

from .items import Item


def _term_score(term: str, label: str, extra: str) -> Optional[int]:
    if label.startswith(term):
        return 0
    if any(word.startswith(term) for word in label.split()):
        return 1
    if term in label:
        return 2
    if term in extra:
        return 3
    return None


def _score(item: Item, terms: list[str]) -> Optional[int]:
    label = item.label.lower()
    extra = " ".join(item.keywords).lower()
    worst = 0
    for term in terms:
        score = _term_score(term, label, extra)
        if score is None:
            return None
        worst = max(worst, score)
    return worst


def search(root: Item, query: str) -> list[Item]:
    """Every action matching all terms, best first: label prefix, word prefix, substring, keyword."""
    terms = query.lower().split()
    if not terms:
        return []
    scored = []
    for item in root.actions():
        score = _score(item, terms)
        if score is not None:
            scored.append((score, item.label.lower(), item))
    scored.sort(key=lambda t: (t[0], t[1]))
    return [item for _s, _l, item in scored]
