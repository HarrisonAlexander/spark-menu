from spark_menu.keymap.catalog import GROUP_ORDER, describe, humanize


def test_group_order():
    assert GROUP_ORDER == ["Tiling", "Windows", "Workspaces", "Apps", "System", "Custom", "Other"]


def test_known_keys():
    assert describe("wm", "close") == ("Close window", "Windows")
    assert describe("forge", "window-swap-left") == ("Swap window left", "Tiling")
    assert describe("media", "screensaver") == ("Lock screen", "System")
    assert describe("forge", "workspace-active-tile-toggle") == ("Workspace tiled ↔ floating", "Tiling")


def test_numbered_patterns():
    assert describe("wm", "switch-to-workspace-3") == ("Go to workspace 3", "Workspaces")
    assert describe("wm", "move-to-workspace-10") == ("Move window to workspace 10", "Workspaces")
    assert describe("dock", "app-hotkey-4") == ("Open dock app 4", "Apps")
    assert describe("shell", "switch-to-application-2") == ("Open dock app 2", "Apps")
    assert describe("shell", "open-new-window-application-5") == ("New window of dock app 5", "Apps")
    assert describe("mutter", "switch-to-session-7") == ("Switch to virtual terminal 7", "System")


def test_custom_uses_name():
    assert describe("custom", "/x/voxtype/", name="Voxtype dictation") == ("Voxtype dictation", "Custom")


def test_unknown_keys_fall_back():
    assert describe("wm", "some-new-thing") == ("Some new thing", "Other")
    assert describe("forge", "window-frobnicate") == ("Window frobnicate", "Tiling")
    assert describe("media", "rfkill") == ("Rfkill", "System")


def test_humanize():
    assert humanize("move-to-monitor-left") == "Move to monitor left"


def test_media_variants_use_base_description():
    assert describe("media", "volume-up-static") == ("Volume up", "System")
    assert describe("media", "volume-down-quiet") == ("Volume down (quiet)", "System")
    assert describe("media", "volume-up-precise") == ("Volume up (fine)", "System")
    assert describe("media", "mic-mute-static") == ("Mute microphone", "System")


def test_media_variant_with_unknown_base_falls_back():
    assert describe("media", "bogus-static") == ("Bogus static", "System")
    assert describe("wm", "volume-up-static") == ("Volume up static", "Other")


def test_media_chained_variant_suffixes():
    assert describe("media", "volume-up-quiet-static") == ("Volume up (quiet)", "System")
    assert describe("media", "volume-down-precise-static") == ("Volume down (fine)", "System")
