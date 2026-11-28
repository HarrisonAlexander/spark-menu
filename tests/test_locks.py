from spark_menu.keymap.locks import (
    BORROWED_LOCK, DOCK_LOCK, FORGE_LOCK, TERMINAL_LOCK, TILING_TERMINAL_PATH, lock_reason, read_borrowed,
)
from spark_menu.keymap.sources import CUSTOM_SCHEMA, DOCK_SCHEMA, MEDIA_SCHEMA

WM = "org.gnome.desktop.wm.keybindings"
SHELL = "org.gnome.shell.keybindings"
MUTTER = "org.gnome.mutter.keybindings"
FORGE = "org.gnome.shell.extensions.forge.keybindings"
VOX = "/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/voxtype/"


def test_read_borrowed(tmp_path):
    snap = tmp_path / "snap"
    snap.write_text(
        f"{WM}\tclose\t['<Alt>F4']\n"
        "org.gnome.mutter\tdynamic-workspaces\ttrue\n"
        "_extension\ttiling-assistant@ubuntu.com\ton\n"
    )
    assert read_borrowed(str(snap)) == frozenset({(WM, "close"), ("org.gnome.mutter", "dynamic-workspaces")})


def test_read_borrowed_missing(tmp_path):
    assert read_borrowed(str(tmp_path / "nope")) is None


def test_lock_rules_tiling_off():
    b = frozenset({(WM, "close")})
    assert lock_reason("forge", FORGE, "window-swap-left", False, b) == FORGE_LOCK
    assert lock_reason("dock", DOCK_SCHEMA, "app-hotkey-1", False, b) == DOCK_LOCK
    term = f"{CUSTOM_SCHEMA}:{TILING_TERMINAL_PATH}"
    assert lock_reason("custom", term, TILING_TERMINAL_PATH, False, b) == TERMINAL_LOCK
    assert lock_reason("wm", WM, "close", False, b) is None
    assert lock_reason("custom", f"{CUSTOM_SCHEMA}:{VOX}", VOX, False, b) is None


def test_lock_rules_tiling_on():
    b = frozenset({(WM, "close"), (MEDIA_SCHEMA, "screensaver")})
    assert lock_reason("wm", WM, "close", True, b) == BORROWED_LOCK
    assert lock_reason("media", MEDIA_SCHEMA, "screensaver", True, b) == BORROWED_LOCK
    assert lock_reason("wm", WM, "begin-move", True, b) is None
    assert lock_reason("custom", f"{CUSTOM_SCHEMA}:{VOX}", VOX, True, b) is None
    assert lock_reason("forge", FORGE, "window-swap-left", True, b) == FORGE_LOCK


def test_missing_snapshot_locks_all_gnome_keys_when_on():
    for source, schema in [("wm", WM), ("shell", SHELL), ("mutter", MUTTER), ("media", MEDIA_SCHEMA)]:
        assert lock_reason(source, schema, "anything", True, None) == BORROWED_LOCK
    assert lock_reason("custom", f"{CUSTOM_SCHEMA}:{VOX}", VOX, True, None) is None
    assert lock_reason("wm", WM, "close", False, None) is None


def test_read_borrowed_fails_closed_on_bad_bytes(tmp_path):
    snap = tmp_path / "snap"
    snap.write_bytes(b"org.gnome.mutter\tkey\t\xff\xfe\x80\n")
    assert read_borrowed(str(snap)) is None
