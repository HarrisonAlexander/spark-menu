from spark_menu.launcher.actions import Commands
from spark_menu.launcher.audio import (
    SOUND_SETTINGS, Volume, clamp, mute_command, parse_connected, parse_sink_name, parse_volume, read_speaker,
    read_volume, set_volume_command,
)
from spark_menu.launcher.items import build_tree

APPS = []
BT = Commands("/lb/spark-menu", None, "/lb/bluetooth")


def kids(item):
    return {c.id: c for c in item.children}


def test_parse_connected():
    assert parse_connected("\tName: JBL Go 4\n\tConnected: yes\n") is True
    assert parse_connected("\tName: JBL Go 4\n\tConnected: no\n") is False
    assert parse_connected("") is None and parse_connected(None) is None
    assert parse_connected("Device 90:F2 not available") is None


def test_parse_volume_and_name():
    assert parse_volume("Volume: 0.82\n") == (82, False)
    assert parse_volume("Volume: 0.40 [MUTED]\n") == (40, True)
    assert parse_volume("Volume: 1.50") == (100, False)
    assert parse_volume(None) is None and parse_volume("nope") is None
    assert parse_sink_name('  * node.description = "JBL Go 4"\n    node.nick = "x"') == "JBL Go 4"
    assert parse_sink_name('    node.nick = "HDMI"') == "HDMI"
    assert parse_sink_name(None) == ""


def test_commands():
    assert set_volume_command(55) == ("wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", "55%")
    assert set_volume_command(130)[-1] == "100%" and set_volume_command(-5)[-1] == "0%"
    assert mute_command(True)[-1] == "1" and mute_command(False)[-1] == "0"
    assert clamp(101) == 100


def test_readers_use_runner():
    table = {("wpctl", "get-volume", "@DEFAULT_AUDIO_SINK@"): "Volume: 0.82\n",
             ("wpctl", "inspect", "@DEFAULT_AUDIO_SINK@"): 'node.description = "JBL Go 4"',
             ("/lb/bluetooth", "status", "jbl"): "Name: JBL Go 4\nConnected: yes\n"}
    run = lambda argv: table.get(tuple(argv))
    assert read_volume(run) == Volume(82, False, "JBL Go 4")
    assert read_volume(lambda argv: None) is None
    assert read_speaker("/lb/bluetooth", run) is True
    assert read_speaker(None, run) is None


def test_speaker_row_shows_state():
    sp = lambda state: kids(build_tree(APPS, None, BT, speaker=state))["speaker"]
    assert sp(True).label == "Disconnect JBL speaker" and sp(True).tag == "CONNECTED · SUPER+B"
    assert sp(False).label == "Connect JBL speaker" and sp(False).tag == "OFF · SUPER+B"
    assert sp(None).label == "JBL speaker: connect / disconnect" and sp(None).tag == "SUPER+B"
    assert all(sp(s).command == ("/lb/bluetooth", "toggle", "jbl") for s in (True, False, None))


def test_volume_group_in_system():
    system = kids(kids(build_tree(APPS, None, BT, dock=True, volume=Volume(82, False, "JBL Go 4")))["system"])
    assert list(system)[:2] == ["system.volume", "system.dock.off"]
    vol = system["system.volume"]
    assert vol.kind == "group" and vol.tag == "82%"
    inside = kids(vol)
    assert list(inside) == ["system.volume.level", "system.volume.mute", "system.volume.settings"]
    assert inside["system.volume.level"].kind == "volume" and inside["system.volume.level"].label == "JBL Go 4"
    assert inside["system.volume.mute"].command == mute_command(True)
    assert inside["system.volume.settings"].command == SOUND_SETTINGS
    muted = kids(kids(kids(build_tree(APPS, None, BT, volume=Volume(40, True)))["system"])["system.volume"])
    assert "system.volume.unmute" in muted and muted["system.volume.unmute"].command == mute_command(False)
    assert muted["system.volume.level"].label == "Output"
    assert "system.volume" not in kids(kids(build_tree(APPS, None, BT))["system"])
