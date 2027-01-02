"""The filter timer program: windows, runs and the pump times. No Home Assistant involved."""

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from custom_components.ospa_compactcontrol.ospa import schedule
from custom_components.ospa_compactcontrol.ospa.schedule import Run, Window

TZ = ZoneInfo("Europe/Berlin")
# The documented example: daily 12:00-16:00, window 2 disabled by its mask, window 3 empty.
EXAMPLE = [43200, 57600, 254, 46800, 86400, 0, 0, 0, 0, 2]
DAILY = schedule.windows(EXAMPLE)
MONDAY = datetime(2027, 1, 4, tzinfo=TZ)


def at(day: int, hour: int, minute: int = 0) -> datetime:
    """A time in the week from Monday, 2027-01-04 (day 0)."""
    return MONDAY + timedelta(days=day, hours=hour, minutes=minute)


def state(mode: int = 2, running: bool = False, override: int = 0, program=EXAMPLE) -> dict:
    return {
        "FilterLaufzeiten": program,
        "FilterBetriebsart": mode,
        "FilteranlageBetrieb": running,
        "FilterpumpeVoruebergehendSchalten": override,
    }


def test_windows() -> None:
    assert [Window(43200, 57600, 254)] == DAILY
    assert schedule.windows([0] * 9 + [2]) == []
    # Past midnight is not documented, and bit 0 is no weekday.
    assert schedule.windows([79200, 7200, 254, 0, 3600, 1, 0, 0, 0, 2]) == []


@pytest.mark.parametrize("value", [None, 5, "12:00", [1, 2, 3], [True] * 10, [1.5] * 10])
def test_windows_refuses_other_values(value) -> None:
    assert schedule.windows(value) is None


def test_runs_daily() -> None:
    assert list(schedule.runs(DAILY, at(0, 0), at(2, 0), TZ)) == [
        Run(at(0, 12), at(0, 16)),
        Run(at(1, 12), at(1, 16)),
    ]
    # A run that overlaps the start counts.
    assert list(schedule.runs(DAILY, at(0, 13), at(0, 14), TZ)) == [Run(at(0, 12), at(0, 16))]


def test_runs_by_weekday() -> None:
    fridays = schedule.windows([46800, 50400, 8, 0, 0, 0, 0, 0, 0, 2])
    assert list(schedule.runs(fridays, at(0, 0), at(14, 0), TZ)) == [
        Run(at(4, 13), at(4, 14)),
        Run(at(11, 13), at(11, 14)),
    ]
    sundays = schedule.windows([0, 3600, 2, 0, 0, 0, 0, 0, 0, 2])
    assert [run.start for run in schedule.runs(sundays, at(0, 0), at(7, 0), TZ)] == [at(6, 0)]


def test_runs_merged() -> None:
    # Overlapping windows, and a window until 24:00 followed by one from 00:00.
    program = schedule.windows([36000, 43200, 254, 39600, 50400, 254, 0, 0, 0, 2])
    assert list(schedule.runs(program, at(0, 0), at(1, 0), TZ)) == [Run(at(0, 10), at(0, 14))]
    program = schedule.windows([79200, 86400, 254, 0, 7200, 254, 0, 0, 0, 2])
    assert list(schedule.runs(program, at(0, 12), at(1, 12), TZ)) == [Run(at(0, 22), at(1, 2))]


def test_runs_on_a_clock_change() -> None:
    # Summer time starts on 2027-03-28 at 02:00: the run keeps its wall clock times.
    program = schedule.windows([3600, 18000, 254, 0, 0, 0, 0, 0, 0, 2])
    day = datetime(2027, 3, 28, tzinfo=TZ)
    [run] = schedule.runs(program, day, day + timedelta(hours=12), TZ)
    assert (run.start.hour, run.end.hour) == (1, 5)
    assert run.end.astimezone(UTC) - run.start.astimezone(UTC) == timedelta(hours=3)


def test_pump_starts() -> None:
    assert schedule.pump_starts(state(), at(0, 10), TZ) == at(0, 12)
    assert schedule.pump_starts(state(), at(0, 17), TZ) == at(1, 12)
    # Temporarily off during a run: until the next start.
    assert schedule.pump_starts(state(override=2), at(0, 13), TZ) == at(1, 12)
    # Not in the timer program, running, temporarily on or no program: nothing to say.
    assert schedule.pump_starts(state(mode=1), at(0, 10), TZ) is None
    assert schedule.pump_starts(state(mode=0), at(0, 10), TZ) is None
    assert schedule.pump_starts(state(running=True), at(0, 10), TZ) is None
    assert schedule.pump_starts(state(override=1), at(0, 10), TZ) is None
    assert schedule.pump_starts(state(program=[0] * 10), at(0, 10), TZ) is None
    assert schedule.pump_starts(state(program=None), at(0, 10), TZ) is None


def test_pump_runs_until() -> None:
    assert schedule.pump_runs_until(state(running=True), at(0, 13), TZ) == at(0, 16)
    # Temporarily on outside a run: the program takes over at its next start.
    assert schedule.pump_runs_until(state(running=True, override=1), at(0, 17), TZ) == at(1, 16)
    assert schedule.pump_runs_until(state(running=True, override=1), at(0, 13), TZ) is None
    # Running outside a run by the program, stopped, or not in the timer program.
    assert schedule.pump_runs_until(state(running=True), at(0, 17), TZ) is None
    assert schedule.pump_runs_until(state(), at(0, 13), TZ) is None
    assert schedule.pump_runs_until(state(mode=0, running=True), at(0, 13), TZ) is None
