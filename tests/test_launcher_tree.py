from spark_menu.launcher.actions import Commands, find_commands, resolve, tiling_state
from spark_menu.launcher.items import (
    LOGOUT_CONFIRM, REBOOT_CONFIRM, SHUTDOWN_CONFIRM, SUSPEND_CONFIRM, AppData, Item, build_tree,
)

CMDS = Commands("/home/h/.local/bin/spark-menu", "/home/h/.local/bin/omarchy-tiling")
APPS = [
    AppData("org.gnome.Nautilus.desktop", "Files", "org.gnome.Nautilus", "File Manager", ("folder", "explorer")),
    AppData("firefox.desktop", "Firefox", "firefox", "Web Browser", ("internet", "www")),
    AppData("com.mitchellh.ghostty.desktop", "Ghostty", "com.mitchellh.ghostty", "Terminal", ()),
]


def kids(item):
    return {c.id: c for c in item.children}


def test_resolve_prefers_path_then_local_bin():
    assert resolve("x", which=lambda n: "/usr/bin/x") == "/usr/bin/x"
    assert resolve("x", which=lambda n: None, local_bin="/lb", exists=lambda p: p == "/lb/x") == "/lb/x"
    assert resolve("x", which=lambda n: None, local_bin="/lb", exists=lambda p: False) is None


def test_find_commands_and_commands():
    cmds = find_commands(which=lambda n: None, local_bin="/lb", exists=lambda p: p == "/lb/spark-menu")
    assert cmds == Commands("/lb/spark-menu", None)
    assert find_commands(which=lambda n: None, local_bin="/lb", exists=lambda p: False).spark_menu == "spark-menu"
    assert CMDS.keys == ("/home/h/.local/bin/spark-menu", "keys")
    assert CMDS.tiling("on") == ("/home/h/.local/bin/omarchy-tiling", "on")


def test_tiling_state():
    assert tiling_state(CMDS, lambda: True, True) is True
    assert tiling_state(CMDS, lambda: False, True) is False
    assert tiling_state(CMDS, lambda: True, False) is None
    assert tiling_state(Commands("spark-menu", None), lambda: True, True) is None


def test_top_level_order_and_tags():
    root = build_tree(APPS, False, CMDS)
    assert root.kind == "group"
    assert [c.id for c in root.children] == ["apps", "keybindings", "tiling", "system"]
    top = kids(root)
    assert top["keybindings"].tag == "SUPER+K"
    assert top["keybindings"].command == ("/home/h/.local/bin/spark-menu", "keys")
    assert top["tiling"].tag == "OFF"
    assert build_tree(APPS, True, CMDS).children[2].tag == "ON"
    assert [c.id for c in build_tree(APPS, None, CMDS).children] == ["apps", "keybindings", "system"]


def test_apps_sorted_with_keywords():
    apps = kids(build_tree(APPS, None, CMDS))["apps"]
    assert apps.kind == "group"
    assert [c.label for c in apps.children] == ["Files", "Firefox", "Ghostty"]
    firefox = apps.children[1]
    assert firefox.app_id == "firefox.desktop"
    assert firefox.location == "App"
    assert firefox.icon == "firefox"
    assert firefox.keywords == ("Web Browser", "internet", "www")
    assert firefox.command is None


def test_tiling_submenu_switches_with_state():
    off = kids(kids(build_tree(APPS, False, CMDS))["tiling"])
    assert list(off) == ["tiling.on", "tiling.keys"]
    assert off["tiling.on"].command == ("/home/h/.local/bin/omarchy-tiling", "on")
    assert off["tiling.on"].wait is True
    assert off["tiling.on"].location == "Tiling"
    assert off["tiling.keys"].command == ("/home/h/.local/bin/spark-menu", "keys")
    on = kids(kids(build_tree(APPS, True, CMDS))["tiling"])
    assert list(on) == ["tiling.off", "tiling.keys"]
    assert on["tiling.off"].command == ("/home/h/.local/bin/omarchy-tiling", "off")


def test_system_actions_and_confirms():
    system = kids(kids(build_tree(APPS, None, CMDS))["system"])
    assert list(system) == ["system.lock", "system.suspend", "system.logout", "system.reboot", "system.shutdown"]
    assert system["system.lock"].command == ("loginctl", "lock-session")
    assert system["system.suspend"].command == ("systemctl", "suspend")
    assert system["system.logout"].command == ("gnome-session-quit", "--logout", "--no-prompt")
    assert system["system.reboot"].command == ("systemctl", "reboot")
    assert system["system.shutdown"].command == ("systemctl", "poweroff")
    assert system["system.lock"].confirm is None
    assert system["system.suspend"].confirm == SUSPEND_CONFIRM and "RustDesk" in SUSPEND_CONFIRM
    assert system["system.logout"].confirm == LOGOUT_CONFIRM == "Log out? Enter = yes, Esc = no."
    assert system["system.reboot"].confirm == REBOOT_CONFIRM == "Reboot the Spark? Enter = yes, Esc = no."
    assert system["system.shutdown"].confirm == SHUTDOWN_CONFIRM
    assert "RustDesk" in SHUTDOWN_CONFIRM and "power button" in SHUTDOWN_CONFIRM
    assert all(i.location == "System" for i in system.values())


def test_actions_walks_leaves_depth_first():
    root = build_tree(APPS, False, CMDS)
    ids = [i.id for i in root.actions()]
    assert ids[:3] == ["app:org.gnome.Nautilus.desktop", "app:firefox.desktop", "app:com.mitchellh.ghostty.desktop"]
    assert ids[3:] == ["keybindings", "tiling.on", "tiling.keys", "system.lock", "system.suspend",
                       "system.logout", "system.reboot", "system.shutdown"]
    assert all(isinstance(i, Item) and i.kind == "action" for i in root.actions())


def test_find_commands_finds_bluetooth():
    cmds = find_commands(which=lambda n: None, local_bin="/lb", exists=lambda p: p in ("/lb/spark-menu", "/lb/bluetooth"))
    assert cmds.bluetooth == "/lb/bluetooth"
    assert CMDS.bluetooth is None
    bt = Commands("/lb/spark-menu", None, "/lb/bluetooth")
    assert bt.speaker_toggle == ("/lb/bluetooth", "toggle", "jbl")


def test_speaker_toggle_item_only_when_bluetooth_command_exists():
    assert "speaker" not in kids(build_tree(APPS, None, CMDS))
    root = build_tree(APPS, False, Commands("/lb/spark-menu", "/lb/omarchy-tiling", "/lb/bluetooth"))
    assert [c.id for c in root.children] == ["apps", "keybindings", "speaker", "tiling", "system"]
    speaker = kids(root)["speaker"]
    assert speaker.kind == "action"
    assert speaker.label == "JBL speaker: connect / disconnect"
    assert speaker.tag == "SUPER+B"
    assert speaker.command == ("/lb/bluetooth", "toggle", "jbl")
    assert speaker.wait is True
    assert {"bluetooth", "speaker", "jbl", "audio"} <= set(speaker.keywords)


def test_dock_state():
    from spark_menu.launcher.actions import DOCK_UUID, dock_state
    assert dock_state(False, [DOCK_UUID], []) is None
    assert dock_state(True, [DOCK_UUID], []) is True
    assert dock_state(True, [DOCK_UUID], [DOCK_UUID]) is False
    assert dock_state(True, [], []) is False


def test_dock_toggle_in_system_group():
    system = lambda root: [c.id for c in kids(root)["system"].children]
    assert "system.dock.off" not in system(build_tree(APPS, None, CMDS))
    on = kids(kids(build_tree(APPS, None, CMDS, dock=True))["system"])["system.dock.off"]
    assert on.label == "Hide dock" and on.tag == "ON" and on.wait is True
    assert on.command == ("gnome-extensions", "disable", "ubuntu-dock@ubuntu.com")
    root = build_tree(APPS, None, CMDS, dock=False)
    assert system(root)[0] == "system.dock.on"
    off = kids(kids(root)["system"])["system.dock.on"]
    assert off.label == "Show dock" and off.tag == "OFF"
    assert off.command == ("gnome-extensions", "enable", "ubuntu-dock@ubuntu.com")
    assert {"dock", "toggle"} <= set(off.keywords)
