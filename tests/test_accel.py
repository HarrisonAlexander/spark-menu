from spark_menu.keymap.accel import normalize, parse_typed


def test_normalize_equivalences():
    assert normalize("<Primary><Shift>d") == normalize("<Shift><Control>D")
    assert normalize("<Super>w") == normalize("<super>W")
    assert normalize("<Shift><Super>Left") == "<Super><Shift>left"
    assert normalize("<Control><Alt>t") == "<Control><Alt>t"
    assert normalize("<Super><Super>k") == "<Super>k"
    assert normalize("XF86AudioMute") == "xf86audiomute"
    assert normalize("") == ""
    assert normalize("<Super>w") != normalize("<Super><Shift>w")


def test_parse_typed_good():
    cases = {
        "super+w": "<Super>w",
        "Super + Shift + Left": "<Shift><Super>Left",
        "ctrl+alt+t": "<Control><Alt>t",
        "win+.": "<Super>period",
        "super+-": "<Super>minus",
        "super+=": "<Super>equal",
        "super++": "<Super>plus",
        "super+enter": "<Super>Return",
        "alt+F4": "<Alt>F4",
        "super+f12": "<Super>F12",
        "super+1": "<Super>1",
        "primary+shift+d": "<Shift><Control>d",
        "super+space": "<Super>space",
        "shift+super+shift+x": "<Shift><Super>x",
    }
    for text, expected in cases.items():
        assert parse_typed(text) == expected, text


def test_parse_typed_bad():
    for text in ["", "   ", "super", "super+shift", "super+w+e", "super++w", "super+w+",
                 "foo+w", "super+notakey"]:
        assert parse_typed(text) is None, text


def test_parse_typed_uses_validator_for_other_names():
    assert parse_typed("super+XF86AudioMute", is_valid_key=lambda k: k == "XF86AudioMute") == "<Super>XF86AudioMute"
    assert parse_typed("super+XF86AudioMute") is None


def test_is_bindable():
    from spark_menu.keymap.accel import is_bindable
    for ok in ["<Super>w", "<Control>a", "<Alt>x", "<Shift><Super>w", "F5", "F24", "<Shift>F1",
               "XF86AudioMute", "xf86audioplay", "Print", "Pause", "Scroll_Lock", "Menu", "<Primary>d"]:
        assert is_bindable(ok), ok
    for bad in ["w", "<Shift>w", "space", "Return", "F25", "Escape", "1", ""]:
        assert not is_bindable(bad), bad


def test_parse_typed_rejects_bare_keys():
    assert parse_typed("w") is None
    assert parse_typed("shift+w") is None
    assert parse_typed("f5") == "F5"
    assert parse_typed("print") == "Print"
    assert parse_typed("super+w") == "<Super>w"
