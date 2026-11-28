import io
import subprocess
import sys
from pathlib import Path

from spark_menu.cli import print_cheatsheet
from spark_menu.keymap.model import build_entries
from spark_menu.keymap.sources import Raw

ROOT = Path(__file__).resolve().parent.parent


def test_print_cheatsheet_format():
    entries = build_entries(
        [
            Raw("forge", "window-swap-left", ("<Shift><Super>Left",)),
            Raw("wm", "close", ("<Super>w", "<Alt>F4")),
        ],
        tiling_on=False,
    )
    out = io.StringIO()
    print_cheatsheet(entries, ["Some note"], False, out)
    text = out.getvalue()
    assert text.splitlines()[0] == "Tiling: OFF"
    assert "== Tiling ==" in text
    assert "== Windows ==" in text
    assert "Swap window left" in text and "SUPER + SHIFT + ←" in text and "(tiling off)" in text
    assert "SUPER + W  |  ALT + F4" in text
    assert text.rstrip().endswith("note: Some note")


def test_bin_print_runs_against_live_gsettings():
    proc = subprocess.run(
        [sys.executable, str(ROOT / "bin" / "spark-menu"), "keys", "--print"],
        capture_output=True, text=True, timeout=30,
    )
    assert proc.returncode == 0, proc.stderr
    assert proc.stdout.startswith("Tiling: ")
    assert "== Windows ==" in proc.stdout


def test_usage_error_exit_code():
    proc = subprocess.run([sys.executable, str(ROOT / "bin" / "spark-menu"), "bogus"],
                          capture_output=True, text=True, timeout=30)
    assert proc.returncode == 2


def test_print_cheatsheet_skips_unassigned():
    entries = build_entries([Raw("wm", "close", ("<Super>w",)), Raw("wm", "minimize", ())], tiling_on=False)
    out = io.StringIO()
    print_cheatsheet(entries, [], False, out)
    assert "Close window" in out.getvalue()
    assert "Minimize" not in out.getvalue()


def test_launch_without_display_fails_cleanly():
    import os
    env = {k: v for k, v in os.environ.items() if k not in ("DISPLAY", "WAYLAND_DISPLAY")}
    proc = subprocess.run([sys.executable, str(ROOT / "bin" / "spark-menu"), "launch"],
                          capture_output=True, text=True, timeout=30, env=env)
    assert proc.returncode == 1
    assert "no display" in proc.stderr
