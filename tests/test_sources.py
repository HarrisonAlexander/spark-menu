from spark_menu.keymap import sources
from spark_menu.keymap.sources import Raw, parse_value, read_all, tiling_active
from tests.fakes import fake_runner

WM = "org.gnome.desktop.wm.keybindings"
SHELL = "org.gnome.shell.keybindings"
MEDIA = "org.gnome.settings-daemon.plugins.media-keys"
FORGE = "org.gnome.shell.extensions.forge.keybindings"
DOCK = "org.gnome.shell.extensions.dash-to-dock"
CUSTOM_PATH = "/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/voxtype/"


def lr(schema, *lines, schemadir=None):
    args = (["--schemadir", schemadir] if schemadir else []) + ["list-recursively", schema]
    bare = schema.split(":", 1)[0]
    return tuple(args), "\n".join(f"{bare} {line}" for line in lines)


def base_table():
    table = dict(
        [
            lr(WM, "close ['<Super>w', '<Alt>F4']", "minimize @as []", "show-desktop ['']"),
            lr(SHELL, "toggle-overview ['<Super>s']"),
            lr(
                MEDIA,
                "screensaver ['<Super>l']",
                "volume-step 6",
                f"custom-keybindings ['{CUSTOM_PATH}']",
            ),
            lr(f"{sources.CUSTOM_SCHEMA}:{CUSTOM_PATH}",
               "binding '<Primary><Shift>d'", "command 'voxtype toggle'", "name 'Voxtype dictation'"),
            lr(FORGE, "window-focus-left ['<Super>Left']", "mod-mask-mouse-tile 'None'",
               schemadir=sources.FORGE_SCHEMADIR),
            lr(DOCK, "hot-keys true", "app-hotkey-1 ['<Super>1']", "dash-max-icon-size 48"),
        ]
    )
    return table


def test_parse_value_variants():
    assert parse_value("['<Super>w', '<Alt>F4']") == ["<Super>w", "<Alt>F4"]
    assert parse_value("@as []") == []
    assert parse_value("true") is True
    assert parse_value("false") is False
    assert parse_value("'<Primary><Shift>d'") == "<Primary><Shift>d"
    assert parse_value("6") == 6
    assert parse_value("uint32 15") == "uint32 15"


def test_read_all_collects_list_values_and_drops_blanks():
    raws, notes = read_all(fake_runner(base_table()))
    by_key = {(r.source, r.key): r for r in raws}
    assert by_key[("wm", "close")].accels == ("<Super>w", "<Alt>F4")
    assert by_key[("wm", "minimize")].accels == ()
    assert by_key[("wm", "show-desktop")].accels == ()
    assert by_key[("shell", "toggle-overview")].accels == ("<Super>s",)
    assert by_key[("media", "screensaver")].accels == ("<Super>l",)
    assert ("media", "volume-step") not in by_key
    assert ("media", "custom-keybindings") not in by_key


def test_read_all_custom_bindings():
    raws, _ = read_all(fake_runner(base_table()))
    custom = [r for r in raws if r.source == "custom"]
    assert custom == [
        Raw("custom", CUSTOM_PATH, ("<Primary><Shift>d",), name="Voxtype dictation", command="voxtype toggle",
            schema=f"{sources.CUSTOM_SCHEMA}:{CUSTOM_PATH}")
    ]


def test_read_all_forge_uses_schemadir_and_skips_mouse_mask():
    raws, _ = read_all(fake_runner(base_table()))
    forge = {r.key: r for r in raws if r.source == "forge"}
    assert forge["window-focus-left"].accels == ("<Super>Left",)
    assert "mod-mask-mouse-tile" not in forge


def test_dock_hotkeys_only_when_enabled():
    raws, _ = read_all(fake_runner(base_table()))
    assert any(r.source == "dock" and r.key == "app-hotkey-1" for r in raws)
    assert not any(r.source == "dock" and r.key == "dash-max-icon-size" for r in raws)

    table = base_table()
    table.update([lr(DOCK, "hot-keys false", "app-hotkey-1 ['<Super>1']")])
    raws, _ = read_all(fake_runner(table))
    assert not any(r.source == "dock" for r in raws)


def test_missing_schemas_become_notes():
    table = base_table()
    del table[lr(FORGE, schemadir=sources.FORGE_SCHEMADIR)[0]]
    del table[lr(DOCK)[0]]
    raws, notes = read_all(fake_runner(table))
    assert not any(r.source == "forge" for r in raws)
    assert "Forge not installed — tiling shortcuts not shown" in notes
    assert "Ubuntu dock settings not found — dock hotkeys not shown" in notes
    # mutter schemas are absent from the table too, and stay silent
    assert not any("mutter" in n for n in notes)


def test_tiling_active(tmp_path):
    state = tmp_path / "active"
    enabled = {("get", "org.gnome.shell", "enabled-extensions"): "['ding@rastersoft.com', 'forge@jmmaranan.com']"}
    disabled = {("get", "org.gnome.shell", "enabled-extensions"): "['ding@rastersoft.com']"}
    assert tiling_active(fake_runner(enabled), str(state)) is False
    state.write_text("")
    assert tiling_active(fake_runner(enabled), str(state)) is True
    assert tiling_active(fake_runner(disabled), str(state)) is False


def test_custom_without_binding_warns(capsys):
    table = base_table()
    table.update([lr(f"{sources.CUSTOM_SCHEMA}:{CUSTOM_PATH}",
                     "name 'Voxtype dictation'", "command 'voxtype toggle'")])
    raws, _ = read_all(fake_runner(table))
    custom = [r for r in raws if r.source == "custom"]
    assert custom == [Raw("custom", CUSTOM_PATH, (), name="Voxtype dictation", command="voxtype toggle",
                          schema=f"{sources.CUSTOM_SCHEMA}:{CUSTOM_PATH}")]
    assert f"spark-menu: custom shortcut {CUSTOM_PATH} has no binding" in capsys.readouterr().err


def test_dock_owns_super_number_when_hotkeys_on():
    table = base_table()
    table.update([lr(SHELL, "toggle-overview ['<Super>s']", "switch-to-application-1 ['<Super>1']")])
    raws, _ = read_all(fake_runner(table))
    assert not any(r.source == "shell" and r.key.startswith("switch-to-application-") for r in raws)
    assert any(r.source == "dock" and r.key == "app-hotkey-1" for r in raws)
    assert any(r.source == "shell" and r.key == "toggle-overview" for r in raws)


def test_shell_app_switch_kept_when_dock_hotkeys_off():
    table = base_table()
    table.update([lr(SHELL, "switch-to-application-1 ['<Super>1']"),
                  lr(DOCK, "hot-keys false", "app-hotkey-1 ['<Super>1']")])
    raws, _ = read_all(fake_runner(table))
    assert any(r.source == "shell" and r.key == "switch-to-application-1" for r in raws)
    assert not any(r.source == "dock" for r in raws)


def test_read_all_records_schemas():
    raws, _ = read_all(fake_runner(base_table()))
    by_key = {(r.source, r.key): r for r in raws}
    assert by_key[("wm", "close")].schema == WM
    assert by_key[("shell", "toggle-overview")].schema == SHELL
    assert by_key[("media", "screensaver")].schema == MEDIA
    assert by_key[("forge", "window-focus-left")].schema == FORGE
    assert by_key[("dock", "app-hotkey-1")].schema == DOCK
    assert by_key[("custom", CUSTOM_PATH)].schema == f"{sources.CUSTOM_SCHEMA}:{CUSTOM_PATH}"
