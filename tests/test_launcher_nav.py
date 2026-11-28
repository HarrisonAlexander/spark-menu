from spark_menu.launcher.actions import Commands
from spark_menu.launcher.items import AppData, build_tree
from spark_menu.launcher.nav import Nav
from spark_menu.launcher.search import search

CMDS = Commands("spark-menu", "omarchy-tiling")
APPS = [
    AppData("firefox.desktop", "Firefox", "firefox", "Web Browser", ("internet",)),
    AppData("org.gnome.Nautilus.desktop", "Files", "", "File Manager", ("folder",)),
    AppData("org.gnome.Settings.desktop", "Settings", "", "", ("preferences",)),
    AppData("x.desktop", "Profile Editor", "", "", ()),
]


def root(tiling=False):
    return build_tree(APPS, tiling, CMDS)


def labels(items):
    return [i.label for i in items]


def test_blank_query_finds_nothing():
    assert search(root(), "") == []
    assert search(root(), "   ") == []


def test_ranking_prefix_then_word_then_substring_then_keyword():
    # "fi": Files, Firefox (label starts) ; Profile Editor contains "fi" mid-word (substring)
    assert labels(search(root(), "fi")) == ["Files", "Firefox", "Profile Editor"]
    # "ed": "Profile Editor" word-start (1) ; nothing else
    assert labels(search(root(), "ed")) == ["Profile Editor"]
    # keyword-only match ranks last
    assert labels(search(root(), "browser")) == ["Firefox"]
    # "re": Reboot starts with it (0); "firefox" contains it (2); Settings via keyword "preferences" (3)
    assert labels(search(root(), "re")) == ["Reboot", "Firefox", "Settings"]


def test_search_spans_levels_and_skips_groups():
    found = labels(search(root(), "t"))
    assert "Tiling" not in found and "System" not in found and "Apps" not in found
    assert "Turn tiling on" in found and "Tiling keys" in found and "Settings" in found


def test_all_terms_must_match_and_case_insensitive():
    assert labels(search(root(), "TURN on")) == ["Turn tiling on"]
    assert search(root(), "turn zzz") == []


def test_keywords_cover_restart_and_power_off():
    assert labels(search(root(), "restart")) == ["Reboot"]
    assert labels(search(root(), "power")) == ["Shut down"]


def test_nav_enter_back_visible():
    nav = Nav(root())
    assert nav.at_top and nav.title() == ""
    assert labels(nav.visible("")) == ["Apps", "Keybindings", "Tiling", "System"]
    system = nav.visible("")[3]
    assert nav.enter(system) is True
    assert not nav.at_top and nav.level is system and nav.title() == "System"
    assert labels(nav.visible("")) == ["Lock", "Suspend", "Log out", "Reboot", "Shut down"]
    assert nav.enter(nav.visible("")[0]) is False      # actions don't open a level
    assert labels(nav.visible("firefox")) == ["Firefox"]  # search ignores the level
    assert nav.back() is True and nav.at_top
    assert nav.back() is False


def test_nav_title_is_breadcrumb():
    nav = Nav(root())
    nav.enter(nav.visible("")[0])
    assert nav.title() == "Apps"
