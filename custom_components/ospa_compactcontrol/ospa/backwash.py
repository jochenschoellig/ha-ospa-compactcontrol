"""Recognize a running filter backwash.

The controller has no datapoint for it, and its schedule is set on the display. A backwash shows
as the water values turning invalid for about three minutes while the filter pump keeps running;
afterwards they continue where they were. See docs/behavior.md ("Filter backwash") in the
Ospa-CompactControl Web S API repository.

Rule: a backwash runs while the water values are invalid, the pump runs, and the pump already
ran with valid values before they turned invalid. That last part tells it from a pump start,
where the values are invalid before the pump runs, and from a pump stop, where the pump stops
before the values turn invalid. A low flow at the measuring cell also makes the values invalid:
that is no backwash.
"""

from collections.abc import Mapping
from typing import Any

from .datapoints import BY_KEY

VALID = BY_KEY["water_values_valid"].name
PUMP = BY_KEY["filter_pump_running"].name
LOW_FLOW = BY_KEY["measuring_cell_low_flow"].name
# The datapoints the tracker reads: observe the state whenever one of them changed.
WATCHED = frozenset((VALID, PUMP, LOW_FLOW))


class BackwashTracker:
    """Feed it the state with `observe`; `running` tells whether a backwash runs."""

    def __init__(self) -> None:
        """Set up a tracker that has not seen a state yet."""
        self.running = False
        # The pump runs and the values were valid since it was last seen off.
        self._ran_with_valid_values = False

    def reset(self) -> None:
        """Forget everything, e.g. after the connection was lost."""
        self.running = False
        self._ran_with_valid_values = False

    def observe(self, state: Mapping[str, Any]) -> bool:
        """Take the current state (German datapoint names, as `OspaClient.state`).

        Returns `running`.
        """
        valid = state.get(VALID)
        pump = state.get(PUMP)
        if valid is None or pump is None:
            # Not reported yet, e.g. between the two messages of the full state.
            return self.running
        if not pump:
            self._ran_with_valid_values = False
            self.running = False
        elif valid:
            self._ran_with_valid_values = True
            self.running = False
        else:
            self.running = self._ran_with_valid_values and state.get(LOW_FLOW) is not True
        return self.running
