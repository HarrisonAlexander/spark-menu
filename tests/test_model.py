from spark_menu.keymap.locks import BORROWED_LOCK, FORGE_LOCK
from spark_menu.keymap.model import (
    Entry, accel_to_display, assigned, build_entries, filter_entries, group_entries, load,
)
from spark_menu.keymap.sources import Raw
from tests.fakes import fake_runner


def test_accel_to_display():
    assert accel_to_display("<Shift><Super>Left") == "SUPER + SHIFT + ←"
    assert accel_to_display("<Super>w") == "SUPER + W"
    assert accel_to_display("<Primary><Shift>d") == "CTRL + SHIFT + D"
    assert accel_to_display("<Control><Alt>Right") == "CTRL + ALT + →"
    assert accel_to_display("<Alt><Super>f") == "SUPER + ALT + F"
    assert accel_to_display("<Super>minus") == "SUPER + -"
    assert accel_to_display("<Shift><Super>equal") == "SUPER + SHIFT + ="
    assert accel_to_display("<Super>Return") == "SUPER + RETURN"
    assert accel_to_display("<Super>Page_Up") == "SUPER + PAGE UP"
    assert accel_to_display("<Super>Period") == "SUPER + ."
    assert accel_to_display("<Alt>F4") == "ALT + F4"
    assert accel_to_display("XF86AudioRaiseVolume") == "VOLUME UP"
    assert accel_to_display("<Shift>XF86AudioNext") == "SHIFT + NEXT TRACK"
    assert accel_to_display("XF86Explorer") == "FILES"
    assert accel_to_display("XF86SomethingOdd") == "XF86SomethingOdd"
    assert accel_to_display("<Super>Up") == "SUPER + ↑"
    assert accel_to_display("<Super>Down") == "SUPER + ↓"
    assert accel_to_display("<Super>Tab") == "SUPER + TAB"
    assert accel_to_display("<Super>space") == "SUPER + SPACE"


def test_build_entries_keeps_unassigned_and_multi_combo():
    raws = [
        Raw("wm", "close", ("<Super>w", "<Alt>F4")),
        Raw("wm", "minimize", ()),
    ]
    entries = {e.key: e for e in build_entries(raws, tiling_on=True)}
    assert entries["close"].description == "Close window"
    assert entries["close"].display == ("SUPER + W", "ALT + F4")
    assert entries["close"].group == "Windows"
    assert entries["close"].unassigned is False
    assert entries["minimize"].unassigned is True
    assert entries["minimize"].display == ()
    assert [e.key for e in assigned(list(entries.values()))] == ["close"]


def test_forge_inactive_when_tiling_off():
    raws = [Raw("forge", "window-swap-left", ("<Shift><Super>Left",)), Raw("wm", "close", ("<Super>w",))]
    off = {e.key: e for e in build_entries(raws, tiling_on=False)}
    assert off["window-swap-left"].active is False
    assert off["close"].active is True
    on = {e.key: e for e in build_entries(raws, tiling_on=True)}
    assert on["window-swap-left"].active is True


def test_custom_entries_use_name():
    raws = [Raw("custom", "/p/voxtype/", ("<Primary><Shift>d",), name="Voxtype dictation", command="x")]
    (entry,) = build_entries(raws, tiling_on=False)
    assert (entry.description, entry.group) == ("Voxtype dictation", "Custom")


def _sample():
    return build_entries(
        [
            Raw("forge", "window-swap-left", ("<Shift><Super>Left",)),
            Raw("forge", "window-focus-left", ("<Super>Left",)),
            Raw("wm", "close", ("<Super>w",)),
            Raw("wm", "switch-to-workspace-2", ("<Super>2",)),
            Raw("wm", "some-new-thing", ("<Super>F12",)),
        ],
        tiling_on=True,
    )


def test_filter_by_description_and_keys():
    entries = _sample()
    assert [e.key for e in filter_entries(entries, "swap")] == ["window-swap-left"]
    assert [e.key for e in filter_entries(entries, "super shift")] == ["window-swap-left"]
    assert {e.key for e in filter_entries(entries, "←")} == {"window-swap-left", "window-focus-left"}
    assert [e.key for e in filter_entries(entries, "WORKSPACE")] == ["switch-to-workspace-2"]
    assert len(filter_entries(entries, "")) == len(entries)
    assert filter_entries(entries, "nothing-matches-this") == []


def test_group_entries_order_and_skips_empty():
    groups = group_entries(_sample())
    assert [name for name, _ in groups] == ["Tiling", "Windows", "Workspaces", "Other"]
    assert [e.description for e in groups[0][1]] == ["Focus window left", "Swap window left"]


def test_load_end_to_end(tmp_path):
    table = {
        ("list-recursively", "org.gnome.desktop.wm.keybindings"):
            "org.gnome.desktop.wm.keybindings close ['<Super>w']",
        ("get", "org.gnome.shell", "enabled-extensions"): "['forge@jmmaranan.com']",
    }
    state = tmp_path / "active"
    state.write_text("")
    entries, notes, tiling_on = load(fake_runner(table), str(state))
    assert tiling_on is True
    assert [e.description for e in entries] == ["Close window"]
    assert "Forge not installed — tiling shortcuts not shown" in notes


WM = "org.gnome.desktop.wm.keybindings"
FORGE = "org.gnome.shell.extensions.forge.keybindings"


def test_build_entries_sets_schema_lock_and_ident():
    raws = [
        Raw("wm", "close", ("<Super>w",), schema=WM),
        Raw("forge", "window-swap-left", ("<Shift><Super>Left",), schema=FORGE),
        Raw("custom", "/p/vox/", ("<Primary><Shift>d",), name="Vox", command="vox", schema="c:/p/vox/"),
    ]
    on = {e.key: e for e in build_entries(raws, tiling_on=True, borrowed=frozenset({(WM, "close")}))}
    assert on["close"].schema == WM
    assert on["close"].lock == BORROWED_LOCK and on["close"].editable is False
    assert on["window-swap-left"].lock == FORGE_LOCK
    assert on["/p/vox/"].lock is None and on["/p/vox/"].editable is True
    assert (on["/p/vox/"].name, on["/p/vox/"].command) == ("Vox", "vox")
    assert on["close"].ident == ("wm", WM, "close")
    off = {e.key: e for e in build_entries(raws, tiling_on=False, borrowed=frozenset({(WM, "close")}))}
    assert off["close"].lock is None


def test_load_reads_snapshot_only_when_tiling_on(tmp_path):
    table = {
        ("list-recursively", WM): f"{WM} close ['<Super>w']",
        ("get", "org.gnome.shell", "enabled-extensions"): "['forge@jmmaranan.com']",
    }
    state = tmp_path / "active"
    snap = tmp_path / "snap"
    snap.write_text(f"{WM}\tclose\t['<Alt>F4']\n")
    entries, _, tiling_on = load(fake_runner(table), str(state), str(snap))
    assert tiling_on is False and entries[0].lock is None
    state.write_text("")
    entries, _, tiling_on = load(fake_runner(table), str(state), str(snap))
    assert tiling_on is True and entries[0].lock == BORROWED_LOCK
    entries, _, _ = load(fake_runner(table), str(state), str(tmp_path / "missing"))
    assert entries[0].lock == BORROWED_LOCK


def test_locks_follow_pending_restore_not_forge(tmp_path):
    from spark_menu.keymap.model import restore_pending
    table = {
        ("list-recursively", WM): f"{WM} close ['<Super>w']",
        ("get", "org.gnome.shell", "enabled-extensions"): "['other@ext']",  # Forge disabled
    }
    state = tmp_path / "active"
    snap = tmp_path / "snap"
    snap.write_text(f"{WM}\tclose\t['<Alt>F4']\n")
    assert restore_pending(str(state)) is False
    state.write_text("")
    assert restore_pending(str(state)) is True
    entries, _, tiling_on = load(fake_runner(table), str(state), str(snap))
    assert tiling_on is False
    assert entries[0].lock == BORROWED_LOCK
    state.unlink()
    entries, _, _ = load(fake_runner(table), str(state), str(snap))
    assert entries[0].lock is None
