from spark_menu.keymap.conflicts import Clash, check, check_all, find_conflicts
from spark_menu.keymap.model import build_entries
from spark_menu.keymap.sources import CUSTOM_SCHEMA, Raw

WM = "org.gnome.desktop.wm.keybindings"
MUTTER = "org.gnome.mutter.keybindings"
FORGE = "org.gnome.shell.extensions.forge.keybindings"
VOX = "/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/voxtype/"


def _entries(tiling_on=False, borrowed=frozenset()):
    entries = build_entries([
        Raw("wm", "close", ("<Super>w", "<Alt>F4"), schema=WM),
        Raw("wm", "minimize", ("<Super>h",), schema=WM),
        Raw("wm", "begin-move", (), schema=WM),
        Raw("forge", "window-toggle-float", ("<Super>t",), schema=FORGE),
        Raw("forge", "window-focus-left", ("<Super>Left",), schema=FORGE),
        Raw("mutter", "toggle-tiled-left", ("<Super>Left",), schema=MUTTER),
        Raw("custom", VOX, ("<Primary><Shift>d",), name="Voxtype dictation", command="voxtype toggle",
            schema=f"{CUSTOM_SCHEMA}:{VOX}"),
        Raw("wm", "panel-run-dialog", ("<Shift><Control>D",), schema=WM),
    ], tiling_on, borrowed)
    return {e.key: e for e in entries}


def test_find_conflicts_marks_both_sides():
    e = _entries()
    assert e["toggle-tiled-left"].clashes == (e["window-focus-left"].description,)
    assert e["window-focus-left"].clashes == (e["toggle-tiled-left"].description,)
    assert e["close"].clashes == ()
    assert e["begin-move"].clashes == ()


def test_find_conflicts_compares_normalised():
    e = _entries()
    assert e[VOX].clashes == (e["panel-run-dialog"].description,)
    found = find_conflicts(list(e.values()))
    assert found[e["panel-run-dialog"].ident] == ("Voxtype dictation",)


def test_check_kinds():
    e = _entries()
    entries = list(e.values())
    assert check(entries, e["minimize"], "<super>T") == [Clash("forge", e["window-toggle-float"], "<super>T")]
    assert check(entries, e["minimize"], "<Super>w") == [Clash("editable", e["close"], "<Super>w")]
    assert check(entries, e["close"], "<Super>w") == []
    assert check(entries, None, "<Super>q") == []
    locked = _entries(tiling_on=True, borrowed=frozenset({(WM, "close")}))
    assert check(list(locked.values()), locked["minimize"], "<Super>w") == [
        Clash("locked", locked["close"], "<Super>w")]


def test_check_all_splits_and_skips_existing_combos():
    e = _entries()
    result = check_all(list(e.values()), e["minimize"], ["<Super>h", "<Super>t", "<Super>w"])
    assert result.blocked == ()
    assert result.warnings == (Clash("forge", e["window-toggle-float"], "<Super>t"),)
    assert result.takeovers == (Clash("editable", e["close"], "<Super>w"),)
    locked = _entries(tiling_on=True, borrowed=frozenset({(WM, "close")}))
    result = check_all(list(locked.values()), None, ["<Super>w"])
    assert result.blocked == (Clash("locked", locked["close"], "<Super>w"),)
