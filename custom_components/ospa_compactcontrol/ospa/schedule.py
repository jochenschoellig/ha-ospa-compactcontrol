"""The filter timer program: when the timer program runs the filter pump.

`FilterLaufzeiten` holds three windows of `[start, end, weekday mask]` and a trailing value:
start and end in seconds since local midnight (86400 = 24:00), the mask with Monday in bit 7
down to Sunday in bit 1; a mask of 0 disables a window. See docs/datapoints.md ("Filter timer
program") and docs/client-guide.md ("Filter pump status") in the Ospa-CompactControl Web S API
repository.

The controller's clock is taken to run in the time zone given to these functions. Windows that
end before they start (past midnight) are not documented and are left out.
"""

from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, tzinfo
from typing import Any

from .commands import FilterMode, FilterOverride
from .datapoints import BY_KEY

SCHEDULE = BY_KEY["filter_schedule"].name
MODE = BY_KEY["filter_mode"].name
PUMP = BY_KEY["filter_pump_running"].name
OVERRIDE = BY_KEY["filter_pump_override"].name
# The datapoints the two functions below read.
WATCHED = frozenset((SCHEDULE, MODE, PUMP, OVERRIDE))

DAY = 86400
WINDOWS = 3


@dataclass(frozen=True, slots=True)
class Window:
    """One window of the timer program: from `start` to `end` seconds on the days of `mask`."""

    start: int
    end: int
    mask: int

    def applies_to(self, day: date) -> bool:
        """True if the window runs on `day`."""
        return bool(self.mask & (1 << (8 - day.isoweekday())))


@dataclass(frozen=True, slots=True)
class Run:
    """The pump running by the timer program, from `start` to `end`."""

    start: datetime
    end: datetime


def windows(value: Any) -> list[Window] | None:
    """The enabled windows of a `FilterLaufzeiten` value; None if the value is not one."""
    if not isinstance(value, Sequence) or isinstance(value, str) or len(value) < 3 * WINDOWS:
        return None
    numbers = value[: 3 * WINDOWS]
    if any(isinstance(n, bool) or not isinstance(n, int) for n in numbers):
        return None
    result = []
    for i in range(WINDOWS):
        start, end, mask = numbers[3 * i : 3 * i + 3]
        if mask & 0b11111110 and 0 <= start < end <= DAY:
            result.append(Window(start, end, mask))
    return result


def runs(program: list[Window], start: datetime, end: datetime, tz: tzinfo) -> Iterator[Run]:
    """The runs that overlap `start` to `end`, in order; overlapping windows are merged."""
    day = start.astimezone(tz).date() - timedelta(days=1)
    last = end.astimezone(tz).date()
    current: Run | None = None
    while day <= last:
        midnight = datetime.combine(day, time(), tz)
        for window in sorted(program, key=lambda w: w.start):
            if not window.applies_to(day):
                continue
            run = Run(
                _at(midnight, window.start, tz),
                _at(midnight, window.end, tz),
            )
            if current is not None and run.start <= current.end:
                current = Run(current.start, max(current.end, run.end))
                continue
            if current is not None and current.end > start and current.start < end:
                yield current
            current = run
        day += timedelta(days=1)
    if current is not None and current.end > start and current.start < end:
        yield current


def _at(midnight: datetime, seconds: int, tz: tzinfo) -> datetime:
    """The wall clock time `seconds` after `midnight`, also on days with a clock change."""
    day = midnight.date() + timedelta(days=seconds // DAY)
    seconds %= DAY
    return datetime.combine(day, time(seconds // 3600, seconds // 60 % 60, seconds % 60), tz)


# How far ahead to look for the next run: a window runs at least once a week.
LOOKAHEAD = timedelta(days=8)


def next_start(program: list[Window], now: datetime, tz: tzinfo) -> datetime | None:
    """The start of the first run after `now`."""
    return next(
        (run.start for run in runs(program, now, now + LOOKAHEAD, tz) if run.start > now), None
    )


def current_or_next_end(program: list[Window], now: datetime, tz: tzinfo) -> datetime | None:
    """The end of the run at `now`, or else of the next run."""
    return next((run.end for run in runs(program, now, now + LOOKAHEAD, tz) if run.end > now), None)


def pump_starts(state: Mapping[str, Any], now: datetime, tz: tzinfo) -> datetime | None:
    """When the timer program starts the stopped pump next; None if it runs or nothing starts it.

    `state` has the German datapoint names, as `OspaClient.state`. Only in the timer program
    (mode 2). Temporarily off ends at the next start as well.
    """
    program = windows(state.get(SCHEDULE))
    if program is None or state.get(MODE) != FilterMode.PROGRAM or state.get(PUMP) is not False:
        return None
    if state.get(OVERRIDE) not in (FilterOverride.PROGRAM, FilterOverride.OFF):
        return None
    return next_start(program, now, tz)


def pump_runs_until(state: Mapping[str, Any], now: datetime, tz: tzinfo) -> datetime | None:
    """When the timer program stops the running pump; None if it is off or runs on.

    `state` has the German datapoint names, as `OspaClient.state`. Only in the timer program
    (mode 2). By the program: the end of the current run. Temporarily on outside a run: the
    controller follows the program again from its next start, so the end of that run.
    Temporarily on during a run is not documented: None.
    """
    program = windows(state.get(SCHEDULE))
    if program is None or state.get(MODE) != FilterMode.PROGRAM or state.get(PUMP) is not True:
        return None
    inside = next(
        (run for run in runs(program, now, now + LOOKAHEAD, tz) if run.start <= now < run.end),
        None,
    )
    override = state.get(OVERRIDE)
    if override == FilterOverride.PROGRAM:
        return inside.end if inside else None
    if override == FilterOverride.ON and inside is None:
        start = next_start(program, now, tz)
        return None if start is None else current_or_next_end(program, start, tz)
    return None
