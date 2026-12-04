"""The rule that tells whether the water values still settle after a pump start."""

import math

from custom_components.ospa_compactcontrol.ospa import SettlingTracker

POOL_OFF = {"WasserwerteGueltig": False, "TempIst_1_2": 5.5, "pHIst": 7.2, "ChlorIst": 0.7}
POOL_OFF |= {"RedoxIst": 730}


def pump_start(tracker: SettlingTracker, until: float) -> dict[float, bool]:
    """Replay a pump start like the one of 2026-12-04 and evaluate once a second.

    The pump starts at 0 s; at 3 s the controller reports valid values that still come from
    the equipment room. The temperature falls from 21.0 °C towards 5.5 °C, pH rises towards
    7.2, both settled after about five minutes. Each value is sent only when it changed.
    """
    state = dict(POOL_OFF)
    tracker.observe(state, 0.0)
    results = {}
    for second in range(int(until) + 1):
        if second >= 3:
            t = second - 3
            state["WasserwerteGueltig"] = True
            state["TempIst_1_2"] = round(5.5 + 15.5 * math.exp(-t / 60), 1)
            state["pHIst"] = round(7.2 - 0.4 * math.exp(-t / 50), 2)
            state["ChlorIst"] = 0.7
            state["RedoxIst"] = 730
            tracker.observe(state, float(second))
        results[second] = tracker.evaluate(float(second))
    return results


def test_not_settling_while_the_pump_is_off() -> None:
    tracker = SettlingTracker()
    tracker.observe(POOL_OFF, 0.0)
    assert tracker.evaluate(0.0) is False
    assert tracker.evaluate(100.0) is False


def test_settling_after_a_pump_start_while_the_temperature_falls() -> None:
    results = pump_start(SettlingTracker(), until=600)
    assert results[2] is False
    assert results[3] is True
    assert results[60] is True
    assert results[180] is True


def test_settled_within_a_few_minutes() -> None:
    results = pump_start(SettlingTracker(), until=600)
    settled = min(second for second, settling in results.items() if second > 3 and not settling)
    assert 200 <= settled <= 420


def test_settled_is_latched_until_the_next_pump_start() -> None:
    tracker = SettlingTracker()
    pump_start(tracker, until=600)
    # Chlorine dosing makes the value jump: no new settling phase.
    tracker.observe({**POOL_OFF, "WasserwerteGueltig": True, "ChlorIst": 0.9}, 601.0)
    assert tracker.evaluate(601.0) is False
    assert tracker.evaluate(640.0) is False
    # Pump off and on again: settling again.
    tracker.observe(POOL_OFF, 700.0)
    assert tracker.evaluate(700.0) is False
    tracker.observe({**POOL_OFF, "WasserwerteGueltig": True, "TempIst_1_2": 20.0}, 710.0)
    assert tracker.evaluate(710.0) is True


def test_a_value_held_since_before_the_window_counts() -> None:
    """The controller sends only changes: a jump just before the window still counts."""
    tracker = SettlingTracker(window=30)
    tracker.observe(POOL_OFF, 0.0)
    tracker.observe({**POOL_OFF, "WasserwerteGueltig": True, "TempIst_1_2": 21.0}, 1.0)
    tracker.observe({**POOL_OFF, "WasserwerteGueltig": True, "TempIst_1_2": 5.5}, 40.0)
    # The window 41..71 s holds only 5.5 °C, and the held value is 5.5 °C as well.
    assert tracker.evaluate(69.0) is True  # window 39..69 s still holds 21.0 °C at its start
    assert tracker.evaluate(71.0) is False


def test_valid_values_at_the_first_observation_count_as_settled() -> None:
    """After connecting to a running pump nobody knows when it started: no hint."""
    tracker = SettlingTracker()
    tracker.observe({**POOL_OFF, "WasserwerteGueltig": True}, 0.0)
    assert tracker.evaluate(0.0) is False


def test_validity_not_reported_yet_is_ignored() -> None:
    """The full state comes in two messages; the water values may arrive before the flag."""
    tracker = SettlingTracker()
    tracker.observe({"TempIst_1_2": 21.0}, 0.0)
    tracker.observe({"TempIst_1_2": 21.0, "WasserwerteGueltig": True}, 0.1)
    assert tracker.evaluate(0.1) is False


def test_reset_forgets_a_pump_start() -> None:
    tracker = SettlingTracker()
    pump_start(tracker, until=10)
    tracker.reset()
    assert tracker.evaluate(11.0) is False
    tracker.observe({**POOL_OFF, "WasserwerteGueltig": True}, 12.0)
    assert tracker.evaluate(12.0) is False
