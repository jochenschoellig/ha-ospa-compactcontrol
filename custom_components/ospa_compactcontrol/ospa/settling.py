"""Detect whether the water values are still settling after the filter pump started.

Right after a pump start the controller already reports `WasserwerteGueltig`, but the probes
still measure the water that stood in the pipes and the equipment room: the temperature can
fall from 21 °C to the pool's 5 °C within minutes. See docs/behavior.md ("Pump start") in the
Ospa-CompactControl Web S API repository. Lido's OspaKit has the same rule (SettlingTracker).

Rule: the values are settled once each of them stayed within a small corridor for `window`
seconds. Settling starts only when a pump start is observed (invalid → valid), and it is
latched: once settled, later jumps (e.g. chlorine dosing) do not bring it back until the pump
stops and starts again. Valid values after a filter backwash (`backwash.py`) are no pump start:
they continue where they were.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from .backwash import WATCHED as BACKWASH_INPUTS
from .backwash import BackwashTracker
from .datapoints import BY_KEY

VALID = BY_KEY["water_values_valid"].name
VALUES = tuple(BY_KEY[key].name for key in ("water_temperature", "ph", "chlorine", "redox"))
# The datapoints the tracker reads: observe the state whenever one of them changed.
WATCHED = frozenset((VALID, *VALUES)) | BACKWASH_INPUTS


@dataclass(frozen=True)
class Corridor:
    """How far each value may move within the window and still count as settled."""

    temperature: float = 0.1
    ph: float = 0.02
    chlorine: float = 0.03
    redox: float = 3.0

    def limits(self) -> tuple[float, ...]:
        """The limits in the order of VALUES."""
        return (self.temperature, self.ph, self.chlorine, self.redox)


class SettlingTracker:
    """Feed it the state with `observe`, ask `evaluate` once a second while it says settling.

    Times are seconds of a monotonic clock. "Settled" is reached when nothing changes, so
    `evaluate` must be called again even without new messages.
    """

    def __init__(
        self,
        window: float = 30.0,
        corridor: Corridor | None = None,
        backwash: BackwashTracker | None = None,
    ) -> None:
        """Set up a tracker that has not seen a state yet.

        It feeds `backwash` itself; pass one to read whether a backwash runs.
        """
        self.window = window
        self.corridor = corridor or Corridor()
        self.backwash = backwash or BackwashTracker()
        self._samples: list[tuple[float, tuple[Any, ...]]] = []
        self._settling_since: float | None = None
        # Whether the last observed state had invalid water values; None before the first one.
        self._last_was_invalid: bool | None = None

    def reset(self) -> None:
        """Forget everything, e.g. after the connection was lost."""
        self._samples = []
        self._settling_since = None
        self._last_was_invalid = None
        self.backwash.reset()

    def observe(self, state: Mapping[str, Any], now: float) -> None:
        """Take the current state (German datapoint names, as `OspaClient.state`)."""
        after_backwash = self.backwash.running
        self.backwash.observe(state)
        valid = state.get(VALID)
        if valid is None:
            # Not reported yet, e.g. between the two messages of the full state.
            return
        if not valid:
            self._samples = []
            self._settling_since = None
            self._last_was_invalid = True
            return
        if self._last_was_invalid and not after_backwash:
            # Pump start observed: the values are valid but not settled yet.
            self._settling_since = now
            self._samples = []
        self._last_was_invalid = False
        if self._settling_since is None:
            return
        values = tuple(state.get(name) for name in VALUES)
        if not self._samples or self._samples[-1][1] != values:
            self._samples.append((now, values))

    def evaluate(self, now: float) -> bool:
        """Apply the rule at `now` and latch the result. True while the values are settling."""
        if self._settling_since is None:
            return False
        if now - self._settling_since < self.window:
            return True
        window_start = now - self.window
        # The samples are in time order. The one held at the start of the window counts too,
        # because the controller only sends changes.
        held = 0
        for index, (stamp, _values) in enumerate(self._samples):
            if stamp <= window_start:
                held = index
        relevant = self._samples[held:]
        for index, limit in enumerate(self.corridor.limits()):
            values = [sample[index] for _time, sample in relevant if sample[index] is not None]
            if values and max(values) - min(values) > limit + 1e-9:
                del self._samples[:held]  # samples before the held one can no longer matter
                return True
        self._settling_since = None
        self._samples = []
        return False
