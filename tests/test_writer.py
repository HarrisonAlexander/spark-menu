import pytest

from spark_menu.keymap.conflicts import Clash
from spark_menu.keymap.model import build_entries
from spark_menu.keymap.sources import CUSTOM_SCHEMA, MEDIA_SCHEMA, Raw
from spark_menu.keymap.writer import CUSTOM_BASE, WriteError, Writer, gvariant_str, gvariant_strv
from tests.fakes import FakeGSettings

WM = "org.gnome.desktop.wm.keybindings"
VOX = f"{CUSTOM_BASE}voxtype/"
VOX_SCHEMA = f"{CUSTOM_SCHEMA}:{VOX}"


def entry(raw):
    return build_entries([raw], tiling_on=False)[0]


def close_entry():
    return entry(Raw("wm", "close", ("<Super>w", "<Alt>F4"), schema=WM))


def vox_entry():
    return entry(Raw("custom", VOX, ("<Primary><Shift>d",), name="Vox", command="vox", schema=VOX_SCHEMA))


def test_gvariant_quoting():
    assert gvariant_str("plain") == "'plain'"
    assert gvariant_str("it's \\ ok") == "'it\\'s \\\\ ok'"
    assert gvariant_strv(["<Super>w", "<Alt>F4"]) == "['<Super>w', '<Alt>F4']"
    assert gvariant_strv([]) == "@as []"


def test_set_accels_gnome():
    fake = FakeGSettings({(WM, "close"): "['<Super>w', '<Alt>F4']"})
    Writer(fake).set_accels(close_entry(), ["<Super>q"])
    assert ["set", WM, "close", "['<Super>q']"] in fake.calls
    assert ["get", WM, "close"] in fake.calls
    Writer(fake).set_accels(close_entry(), [])
    assert fake.values[(WM, "close")] == "@as []"


def test_set_accels_custom():
    fake = FakeGSettings({(VOX_SCHEMA, "binding"): "'<Primary><Shift>d'"})
    Writer(fake).set_accels(vox_entry(), ["<Super>e"])
    assert fake.values[(VOX_SCHEMA, "binding")] == "'<Super>e'"
    Writer(fake).set_accels(vox_entry(), [])
    assert fake.values[(VOX_SCHEMA, "binding")] == "''"
    with pytest.raises(ValueError):
        Writer(fake).set_accels(vox_entry(), ["<Super>e", "<Super>r"])


def test_write_failure_and_readback_mismatch():
    with pytest.raises(WriteError):
        Writer(FakeGSettings({(WM, "close"): "['<Super>w']"}, fail={(WM, "close")})).set_accels(
            close_entry(), ["<Super>q"])
    with pytest.raises(WriteError):
        Writer(FakeGSettings({(WM, "close"): "['<Super>w']"}, ignore={(WM, "close")})).set_accels(
            close_entry(), ["<Super>q"])


def test_reset():
    fake = FakeGSettings({(WM, "close"): "['<Super>q']"})
    Writer(fake).reset(close_entry())
    assert fake.calls[-1] == ["reset", WM, "close"]
    with pytest.raises(ValueError):
        Writer(fake).reset(vox_entry())


def test_add_custom_picks_lowest_free_number():
    listed = f"['{CUSTOM_BASE}custom0/', '{VOX}', '{CUSTOM_BASE}custom2/']"
    fake = FakeGSettings({(MEDIA_SCHEMA, "custom-keybindings"): listed})
    path = Writer(fake).add_custom("Say hi", "notify-send 'hi'", "<Super>e")
    assert path == f"{CUSTOM_BASE}custom1/"
    schema = f"{CUSTOM_SCHEMA}:{path}"
    assert fake.values[(schema, "name")] == "'Say hi'"
    assert fake.values[(schema, "command")] == "'notify-send \\'hi\\''"
    assert fake.values[(schema, "binding")] == "'<Super>e'"
    assert fake.values[(MEDIA_SCHEMA, "custom-keybindings")] == (
        f"['{CUSTOM_BASE}custom0/', '{VOX}', '{CUSTOM_BASE}custom2/', '{CUSTOM_BASE}custom1/']")


def test_add_custom_to_empty_list():
    fake = FakeGSettings({(MEDIA_SCHEMA, "custom-keybindings"): "@as []"})
    assert Writer(fake).add_custom("A", "a", "<Super>e") == f"{CUSTOM_BASE}custom0/"


def test_add_custom_cleans_up_when_list_write_fails():
    fake = FakeGSettings({(MEDIA_SCHEMA, "custom-keybindings"): "@as []"},
                         fail={(MEDIA_SCHEMA, "custom-keybindings")})
    with pytest.raises(WriteError):
        Writer(fake).add_custom("A", "a", "<Super>e")
    schema = f"{CUSTOM_SCHEMA}:{CUSTOM_BASE}custom0/"
    assert ["reset-recursively", schema] in fake.calls
    assert not any(k[0] == schema for k in fake.values)


def test_update_custom():
    fake = FakeGSettings({(VOX_SCHEMA, "name"): "'Vox'", (VOX_SCHEMA, "command"): "'vox'",
                          (VOX_SCHEMA, "binding"): "'<Primary><Shift>d'"})
    Writer(fake).update_custom(vox_entry(), "Voice", "voxtype toggle", "<Super>v")
    assert fake.values[(VOX_SCHEMA, "name")] == "'Voice'"
    assert fake.values[(VOX_SCHEMA, "command")] == "'voxtype toggle'"
    assert fake.values[(VOX_SCHEMA, "binding")] == "'<Super>v'"


def test_delete_custom():
    other = f"{CUSTOM_BASE}custom0/"
    fake = FakeGSettings({(MEDIA_SCHEMA, "custom-keybindings"): f"['{VOX}', '{other}']",
                          (VOX_SCHEMA, "name"): "'Vox'", (VOX_SCHEMA, "binding"): "'<Primary><Shift>d'"})
    Writer(fake).delete_custom(vox_entry())
    assert fake.values[(MEDIA_SCHEMA, "custom-keybindings")] == f"['{other}']"
    assert fake.calls[-1] == ["reset-recursively", VOX_SCHEMA]
    assert (VOX_SCHEMA, "name") not in fake.values


def test_take_over_removes_combo_then_applies():
    fake = FakeGSettings({(WM, "close"): "['<Super>w', '<Alt>F4']"})
    applied = []
    Writer(fake).take_over([Clash("editable", close_entry(), "<super>W")], lambda: applied.append(1))
    assert fake.values[(WM, "close")] == "['<Alt>F4']"
    assert applied == [1]


def test_take_over_rolls_back_when_apply_fails():
    fake = FakeGSettings({(WM, "close"): "['<Super>w', '<Alt>F4']"})

    def boom():
        raise WriteError("boom")

    with pytest.raises(WriteError, match="boom"):
        Writer(fake).take_over([Clash("editable", close_entry(), "<Super>w")], boom)
    assert fake.values[(WM, "close")] == "['<Super>w', '<Alt>F4']"


def test_take_over_rolls_back_on_any_exception():
    fake = FakeGSettings({(WM, "close"): "['<Super>w', '<Alt>F4']"})

    def boom():
        raise ValueError("bad")

    with pytest.raises(ValueError, match="bad"):
        Writer(fake).take_over([Clash("editable", close_entry(), "<Super>w")], boom)
    assert fake.values[(WM, "close")] == "['<Super>w', '<Alt>F4']"


def test_take_over_restores_owner_whose_write_fails_readback():
    fake = FakeGSettings({(WM, "close"): "['<Super>w', '<Alt>F4']"}, ignore={(WM, "close")})
    fake.values[(WM, "close")] = "['<Super>w', '<Alt>F4']"
    with pytest.raises(WriteError):
        Writer(fake).take_over([Clash("editable", close_entry(), "<Super>w")], lambda: None)
    # the failed write was followed by a restore attempt
    assert [c for c in fake.calls if c[0] == "set"] == [
        ["set", WM, "close", "['<Alt>F4']"], ["set", WM, "close", "['<Super>w', '<Alt>F4']"]]


def test_take_over_reports_failed_restore():
    class Flaky(FakeGSettings):
        def __call__(self, args):
            if args[0] == "set" and "<Super>w" in args[3]:
                return None  # restore fails
            return super().__call__(args)

    fake = Flaky({(WM, "close"): "['<Super>w', '<Alt>F4']"})

    def boom():
        raise WriteError("boom")

    with pytest.raises(WriteError, match="Close window") as info:
        Writer(fake).take_over([Clash("editable", close_entry(), "<Super>w")], boom)
    assert "may be left changed" in str(info.value)
    assert isinstance(info.value.__cause__, WriteError) and "boom" in str(info.value.__cause__)
