"""Changing shortcuts with gsettings. Every set is read back. No GTK."""

from __future__ import annotations

from typing import TYPE_CHECKING, Callable

from .accel import normalize
from .sources import CUSTOM_SCHEMA, MEDIA_SCHEMA, Runner, gsettings_runner, parse_value

if TYPE_CHECKING:
    from .conflicts import Clash
    from .model import Entry

CUSTOM_BASE = "/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/"


class WriteError(RuntimeError):
    pass


def gvariant_str(s: str) -> str:
    return "'" + s.replace("\\", "\\\\").replace("'", "\\'") + "'"


def gvariant_strv(items: list[str]) -> str:
    return "[" + ", ".join(gvariant_str(i) for i in items) + "]" if items else "@as []"


class Writer:
    def __init__(self, run: Runner = gsettings_runner):
        self.run = run

    def _call(self, *args: str) -> str:
        out = self.run(list(args))
        if out is None:
            raise WriteError("gsettings " + " ".join(args[:3]) + " failed")
        return out

    def _set(self, schema: str, key: str, text: str, expected: object) -> None:
        self._call("set", schema, key, text)
        got = self.run(["get", schema, key])
        if got is None or parse_value(got) != expected:
            raise WriteError(f"{key} did not save (read back {got!r})")

    def _custom_list(self) -> list[str]:
        out = self.run(["get", MEDIA_SCHEMA, "custom-keybindings"])
        if out is None:
            raise WriteError("could not read the custom shortcut list")
        value = parse_value(out)
        return [p for p in value if isinstance(p, str)] if isinstance(value, list) else []

    def _set_list(self, paths: list[str]) -> None:
        self._set(MEDIA_SCHEMA, "custom-keybindings", gvariant_strv(paths), paths)

    def set_accels(self, entry: "Entry", accels: list[str]) -> None:
        accels = [a for a in accels if a]
        if entry.source == "custom":
            if len(accels) > 1:
                raise ValueError("a custom shortcut holds one combo")
            value = accels[0] if accels else ""
            self._set(entry.schema, "binding", gvariant_str(value), value)
        else:
            self._set(entry.schema, entry.key, gvariant_strv(accels), accels)

    def reset(self, entry: "Entry") -> None:
        if entry.source == "custom":
            raise ValueError("custom shortcuts have no default")
        self._call("reset", entry.schema, entry.key)

    def add_custom(self, name: str, command: str, accel: str) -> str:
        paths = self._custom_list()
        n = 0
        while f"{CUSTOM_BASE}custom{n}/" in paths:
            n += 1
        path = f"{CUSTOM_BASE}custom{n}/"
        schema = f"{CUSTOM_SCHEMA}:{path}"
        try:
            self._set(schema, "name", gvariant_str(name), name)
            self._set(schema, "command", gvariant_str(command), command)
            self._set(schema, "binding", gvariant_str(accel), accel)
            self._set_list(paths + [path])
        except WriteError:
            self.run(["reset-recursively", schema])
            raise
        return path

    def update_custom(self, entry: "Entry", name: str, command: str, accel: str) -> None:
        self._set(entry.schema, "name", gvariant_str(name), name)
        self._set(entry.schema, "command", gvariant_str(command), command)
        self._set(entry.schema, "binding", gvariant_str(accel), accel)

    def delete_custom(self, entry: "Entry") -> None:
        self._set_list([p for p in self._custom_list() if p != entry.key])
        self._call("reset-recursively", entry.schema)

    def take_over(self, clashes: list["Clash"], apply: Callable[[], object]) -> None:
        """Remove each clashing combo from its owner, then apply(); undo the removals if that fails."""
        removals: dict = {}
        for clash in clashes:
            _owner, drop = removals.setdefault(clash.other.ident, (clash.other, set()))
            drop.add(normalize(clash.accel))
        done = []
        try:
            for owner, drop in removals.values():
                done.append(owner)  # before the write: restoring an unchanged owner is harmless
                self.set_accels(owner, [a for a in owner.accels if normalize(a) not in drop])
            apply()
        except Exception as exc:
            failed = []
            for owner in reversed(done):
                try:
                    self.set_accels(owner, list(owner.accels))
                except Exception:
                    failed.append(owner.description)
            if failed:
                raise WriteError("Couldn't restore " + ", ".join(failed)
                                 + "; those shortcuts may be left changed. Check them in the list.") from exc
            raise
