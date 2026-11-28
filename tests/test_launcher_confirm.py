from spark_menu.launcher.confirm import CONFIRM_DELAY, EnterGate


class Clock:
    def __init__(self):
        self.t = 100.0

    def __call__(self):
        return self.t


def make():
    clock = Clock()
    return EnterGate(clock), clock


def test_held_enter_never_fires_confirm():
    gate, clock = make()
    assert gate.press() is True        # the Enter that opens the confirm
    gate.shown()
    for _ in range(50):                # auto-repeat, no release
        clock.t += 0.03
        assert gate.press(CONFIRM_DELAY) is False
    clock.t += 5
    assert gate.press(CONFIRM_DELAY) is False


def test_release_then_press_fires():
    gate, clock = make()
    gate.press()
    gate.shown()
    clock.t += 0.4
    gate.release()
    assert gate.press(CONFIRM_DELAY) is True


def test_press_within_delay_ignored_even_after_release():
    gate, clock = make()
    gate.press()
    gate.shown()
    clock.t += 0.05
    gate.release()
    clock.t += 0.1
    assert gate.press(CONFIRM_DELAY) is False
    gate.release()
    clock.t += 0.3
    assert gate.press(CONFIRM_DELAY) is True


def test_mouse_opened_confirm_fires_after_delay():
    gate, clock = make()
    gate.shown()                       # Enter not held
    clock.t += 0.1
    assert gate.press(CONFIRM_DELAY) is False
    gate.release()
    clock.t += 0.3
    assert gate.press(CONFIRM_DELAY) is True


def test_level_change_needs_release():
    gate, clock = make()
    assert gate.press() is True        # Enter enters a group
    gate.shown()
    assert gate.press() is False       # repeat must not activate first row
    gate.release()
    assert gate.press() is True


def test_normal_enter_without_shown_acts():
    gate, _ = make()
    assert gate.press() is True
    gate.release()
    assert gate.press() is True


def test_enter_held_from_inside_the_delay_never_fires():
    gate, clock = make()
    gate.shown()                       # opened by mouse, Enter not held
    clock.t += 0.1
    assert gate.press(CONFIRM_DELAY) is False   # too soon
    for _ in range(30):                # keep holding: auto-repeat past the delay
        clock.t += 0.03
        assert gate.press(CONFIRM_DELAY) is False
    gate.release()
    clock.t += 0.05
    assert gate.press(CONFIRM_DELAY) is True
