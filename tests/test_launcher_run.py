import json
import subprocess

from spark_menu.launcher.forge_rule import ensure_float_rule
from spark_menu.launcher.run import notify_send, run_command


class FakeProc:
    def __init__(self, returncode=0, err=""):
        self.returncode = returncode
        self._err = err

    def communicate(self):
        return ("", self._err)


class FakePopen:
    def __init__(self, returncode=0, err="", raise_exc=None):
        self.calls = []
        self.returncode, self.err, self.raise_exc = returncode, err, raise_exc

    def __call__(self, argv, **kwargs):
        self.calls.append((list(argv), kwargs))
        if self.raise_exc:
            raise self.raise_exc
        return FakeProc(self.returncode, self.err)


def test_run_detached_without_wait():
    popen, notes = FakePopen(), []
    assert run_command(("systemctl", "suspend"), wait=False, notify=notes.append, popen=popen) is True
    argv, kwargs = popen.calls[0]
    assert argv == ["systemctl", "suspend"]
    assert kwargs["start_new_session"] is True
    assert kwargs["stdout"] is subprocess.DEVNULL and kwargs["stderr"] is subprocess.DEVNULL
    assert notes == []


def test_wait_success_and_failure_notifies_first_stderr_line():
    notes = []
    assert run_command(("/lb/omarchy-tiling", "on"), True, notes.append, FakePopen(0)) is True
    assert notes == []
    popen = FakePopen(1, "\nGNOME Shell hasn't loaded Forge yet\n  at foo.js:1\nTraceback...\n\n")
    assert run_command(("/lb/omarchy-tiling", "on"), True, notes.append, popen) is False
    assert popen.calls[0][1]["stderr"] is subprocess.PIPE
    assert notes == ["omarchy-tiling on failed: GNOME Shell hasn't loaded Forge yet"]
    notes.clear()
    run_command(("/lb/omarchy-tiling", "off"), True, notes.append, FakePopen(3, ""))
    assert notes == ["omarchy-tiling off failed: exit code 3"]


def test_spawn_error_and_missing_command():
    notes = []
    assert run_command(("nope", "x"), False, notes.append, FakePopen(raise_exc=FileNotFoundError(2, "No such file or directory"))) is False
    assert notes == ["nope x failed: No such file or directory"]
    notes.clear()
    assert run_command((None, "on"), True, notes.append, FakePopen()) is False
    assert notes == ["command on: not installed"]


def test_notify_send_falls_back_to_stderr(capsys):
    popen = FakePopen()
    notify_send("hello", popen=popen)
    assert popen.calls[0][0] == ["notify-send", "Spark Menu", "hello"]
    notify_send("hello", popen=FakePopen(raise_exc=FileNotFoundError(2, "x")))
    assert "spark-menu: hello" in capsys.readouterr().err


def test_forge_rule_from_default_copy(tmp_path):
    default = tmp_path / "default.json"
    default.write_text(json.dumps({"overrides": [{"wmClass": "Conky", "mode": "float"}]}))
    user = tmp_path / "cfg" / "config" / "windows.json"
    assert ensure_float_rule(str(user), str(default)) is True
    data = json.loads(user.read_text())
    assert data["overrides"] == [{"wmClass": "Conky", "mode": "float"},
                                 {"wmClass": "dev.spark.Launcher", "mode": "float"}]
    assert ensure_float_rule(str(user), str(default)) is False  # idempotent


def test_forge_rule_keeps_user_file_and_backs_it_up(tmp_path):
    user = tmp_path / "windows.json"
    original = {"overrides": [{"wmClass": "Mine", "mode": "tile"}], "other": 1}
    user.write_text(json.dumps(original))
    assert ensure_float_rule(str(user), str(tmp_path / "missing.json")) is True
    data = json.loads(user.read_text())
    assert data["other"] == 1
    assert data["overrides"][-1] == {"wmClass": "dev.spark.Launcher", "mode": "float"}
    backup = tmp_path / "windows.json.pre-spark-menu"
    assert json.loads(backup.read_text()) == original


def test_forge_rule_with_nothing_existing(tmp_path):
    user = tmp_path / "windows.json"
    assert ensure_float_rule(str(user), str(tmp_path / "missing.json")) is True
    assert json.loads(user.read_text()) == {"overrides": [{"wmClass": "dev.spark.Launcher", "mode": "float"}]}


def test_forge_rule_idempotent_on_existing_user_file(tmp_path):
    user = tmp_path / "windows.json"
    user.write_text(json.dumps({"overrides": []}))
    assert ensure_float_rule(str(user), str(tmp_path / "missing.json")) is True
    first = user.read_text()
    assert ensure_float_rule(str(user), str(tmp_path / "missing.json")) is False
    assert user.read_text() == first
