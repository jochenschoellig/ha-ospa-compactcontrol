"""The rule that recognizes a running filter backwash, and that it is no pump start."""

from custom_components.ospa_compactcontrol.ospa import BackwashTracker, SettlingTracker

VALUES = {"TempIst_1_2": 5.5, "pHIst": 7.12, "ChlorIst": 0.62, "RedoxIst": 741}
RUNNING = {**VALUES, "FilteranlageBetrieb": True, "WasserwerteGueltig": True}


def test_backwash_while_the_pump_runs() -> None:
    """As on 2026-12-04 and 2026-12-11: the values are invalid for three minutes at 13:00."""
    tracker = BackwashTracker()
    assert tracker.observe(RUNNING) is False
    assert tracker.observe({**RUNNING, "WasserwerteGueltig": False}) is True
    # The fresh water valve opens a second before the values are valid again.
    assert tracker.observe({**RUNNING, "WasserwerteGueltig": False, "MvFrischwasser": True}) is True
    assert tracker.observe({**RUNNING, "MvFrischwasser": True}) is False


def test_no_backwash_at_a_pump_start() -> None:
    tracker = BackwashTracker()
    assert (
        tracker.observe({**VALUES, "FilteranlageBetrieb": False, "WasserwerteGueltig": False})
        is False
    )
    # The pump reports running about a second before the values are valid.
    assert (
        tracker.observe({**VALUES, "FilteranlageBetrieb": True, "WasserwerteGueltig": False})
        is False
    )
    assert tracker.observe(RUNNING) is False


def test_no_backwash_at_a_pump_stop() -> None:
    """The pump stops 0.5 to 1 s before the values turn invalid."""
    tracker = BackwashTracker()
    tracker.observe(RUNNING)
    assert tracker.observe({**RUNNING, "FilteranlageBetrieb": False}) is False
    stopped = {**RUNNING, "FilteranlageBetrieb": False, "WasserwerteGueltig": False}
    assert tracker.observe(stopped) is False


def test_no_backwash_when_connected_to_invalid_values() -> None:
    """Nobody knows why the values are invalid when the first state shows it."""
    tracker = BackwashTracker()
    assert tracker.observe({**RUNNING, "WasserwerteGueltig": False}) is False


def test_low_flow_is_no_backwash() -> None:
    tracker = BackwashTracker()
    tracker.observe(RUNNING)
    low_flow = {**RUNNING, "WasserwerteGueltig": False, "DurchflussmangelMesswertgeber": True}
    assert tracker.observe(low_flow) is False


def test_reset_forgets_the_running_pump() -> None:
    tracker = BackwashTracker()
    tracker.observe(RUNNING)
    tracker.reset()
    assert tracker.observe({**RUNNING, "WasserwerteGueltig": False}) is False


def test_values_after_a_backwash_are_not_settling() -> None:
    tracker = SettlingTracker()
    tracker.observe(RUNNING, 0.0)
    tracker.observe({**RUNNING, "WasserwerteGueltig": False}, 1.0)
    assert tracker.backwash.running is True
    assert tracker.evaluate(1.0) is False
    tracker.observe(RUNNING, 181.0)
    assert tracker.backwash.running is False
    assert tracker.evaluate(181.0) is False
    assert tracker.evaluate(200.0) is False


def test_a_pump_start_after_a_backwash_still_settles() -> None:
    tracker = SettlingTracker()
    tracker.observe(RUNNING, 0.0)
    tracker.observe({**RUNNING, "WasserwerteGueltig": False}, 1.0)
    tracker.observe({**RUNNING, "FilteranlageBetrieb": False, "WasserwerteGueltig": False}, 2.0)
    tracker.observe({**RUNNING, "WasserwerteGueltig": False}, 100.0)
    tracker.observe({**RUNNING, "TempIst_1_2": 21.0}, 101.0)
    assert tracker.evaluate(101.0) is True
