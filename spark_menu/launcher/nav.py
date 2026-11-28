"""Moving through the launcher's levels. No GTK, no Gio."""

from __future__ import annotations

from .items import Item
from .search import search


class Nav:
    def __init__(self, root: Item):
        self.root = root
        self._stack = [root]

    @property
    def level(self) -> Item:
        return self._stack[-1]

    @property
    def at_top(self) -> bool:
        return len(self._stack) == 1

    def enter(self, item: Item) -> bool:
        if item.kind != "group":
            return False
        self._stack.append(item)
        return True

    def back(self) -> bool:
        if self.at_top:
            return False
        self._stack.pop()
        return True

    def visible(self, query: str) -> list[Item]:
        if query.strip():
            return search(self.root, query)
        return list(self.level.children)

    def title(self) -> str:
        return " › ".join(item.label for item in self._stack[1:])
