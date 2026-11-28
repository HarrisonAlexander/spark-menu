from spark_menu.keymap.model import (
    Entry, accel_to_display, build_entries, filter_entries, group_entries, load,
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


def test_build_entries_drops_empty_and_keeps_multi_combo():
    raws = [
        Raw("wm", "close", ("<Super>w", "<Alt>F4")),
        Raw("wm", "minimize", ()),
    ]
    entries = build_entries(raws, tiling_on=True)
    assert len(entries) == 1
    assert entries[0].description == "Close window"
    assert entries[0].display == ("SUPER + W", "ALT + F4")
    assert entries[0].group == "Windows"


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
