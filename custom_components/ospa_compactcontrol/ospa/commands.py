"""The closed list of commands this client can send.

Every write the client sends is built here, exactly as documented in docs/commands.md of the
Ospa-CompactControl Web S API repository, and OspaClient.write refuses anything else. There are
deliberately no cover commands: a moving cover can trap and drown people (docs/safety.md).
"""

from dataclasses import dataclass
from enum import IntEnum
from typing import Any

from .exceptions import OspaCommandNotAllowedError

TARGET_TEMPERATURE_MIN = 3.0
TARGET_TEMPERATURE_MAX = 38.0
TARGET_TEMPERATURE_STEP = 0.2


class FilterMode(IntEnum):
    """Values of FilterBetriebsart, as “Ein”, “Aus” and “Uhrzeit” on the controller's display."""

    ON = 0  # the pump runs continuously
    OFF = 1  # the pump does not run: no filtering, no heating
    PROGRAM = 2  # the timer program


class FilterOverride(IntEnum):
    """Values of FilterpumpeVoruebergehendSchalten."""

    PROGRAM = 0  # follow the timer program (unverified on a real controller)
    ON = 1  # temporarily on, until the next program start
    OFF = 2  # temporarily off, until the next program start


@dataclass(frozen=True, slots=True)
class Command:
    """One write and how the controller confirms it.

    The controller confirms a write by pushing a value; `confirm` is the datapoint that carries
    it and `expected` the value (numbers compared with `tolerance`). `requires` lists datapoint
    values the controller's state must have before the command may be sent.
    """

    datapoint: str
    value: Any
    confirm: str
    expected: Any
    tolerance: float = 0.0
    requires: tuple[tuple[str, Any], ...] = ()

    def check(self, state: dict[str, Any]) -> None:
        """Raises OspaCommandNotAllowedError unless the state allows this command."""
        for name, value in self.requires:
            if state.get(name) != value:
                raise OspaCommandNotAllowedError(
                    f"{self.datapoint} needs {name} = {value!r}, the controller reports "
                    f"{state.get(name)!r}"
                )

    def is_confirmed_by(self, reported: Any) -> bool:
        """True if `reported`, a value of `confirm`, confirms this command."""
        if self.tolerance and _is_number(reported) and _is_number(self.expected):
            return abs(reported - self.expected) < self.tolerance
        return reported == self.expected and type(reported) is type(self.expected)


def _is_number(value: Any) -> bool:
    return isinstance(value, int | float) and not isinstance(value, bool)


def set_target_temperature(celsius: float) -> Command:
    """Target water temperature, 3 to 38 °C, rounded to the controller's 0.2 °C grid."""
    if not TARGET_TEMPERATURE_MIN <= celsius <= TARGET_TEMPERATURE_MAX:
        raise ValueError(
            f"target temperature {celsius} °C is outside "
            f"{TARGET_TEMPERATURE_MIN} to {TARGET_TEMPERATURE_MAX} °C"
        )
    value = round(round(celsius / TARGET_TEMPERATURE_STEP) * TARGET_TEMPERATURE_STEP, 1)
    return Command("TempSoll_1", value, "TempSoll_1", value, tolerance=0.05)


def set_light(on: bool) -> Command:
    """Switch the underwater light on or off. Does not change the scene."""
    return Command(
        "Uws1SchwimmbeckenEin",
        bool(on),
        "Uws1SchwimmbeckenEin",
        bool(on),
        requires=(("LichtVorhanden", True),),
    )


def select_light_scene(scene: int) -> Command:
    """Select a light scene (0-based). Does not switch the light on. Only with DMX."""
    if isinstance(scene, bool) or not isinstance(scene, int) or scene < 0:
        raise ValueError(f"invalid light scene {scene!r}")
    return Command(
        "AppLichtSzene",
        [scene, 1, 0, 0, 0, 0, 0, 0],
        "LichtSzene",
        scene,
        requires=(("DmxLichtsteuerungVorhanden", True),),
    )


LIGHT_SCENES = 6  # the web app offers scenes 0 to 5


def save_light_scene(
    scene: int,
    red: int,
    green: int,
    blue: int,
    white: int,
    *,
    speed: int = 0,
    color_change: bool = False,
) -> Command:
    """Store new values in a light scene (0-based). Only with DMX.

    Colors and speed are 0 to 255; with `color_change` the light cycles through colors at
    `speed` (0 slow, 255 fast). Saving neither switches the light on nor selects the scene.
    The controller confirms with the scene's new values.
    """
    if isinstance(scene, bool) or not isinstance(scene, int) or not 0 <= scene < LIGHT_SCENES:
        raise ValueError(f"invalid light scene {scene!r}")
    values = [red, green, blue, white, speed]
    if any(isinstance(v, bool) or not isinstance(v, int) or not 0 <= v <= 255 for v in values):
        raise ValueError(f"light scene values must be integers from 0 to 255, got {values!r}")
    values.append(1 if color_change else 0)
    return Command(
        "AppLichtSzene",
        [scene, 3, *values],
        "AppLichtSzene",
        [scene, 0, *values],
        requires=(("DmxLichtsteuerungVorhanden", True),),
    )


def set_filter_mode(mode: FilterMode) -> Command:
    """Set the filter mode, as on the controller's display. The web app never sends this.

    The controller confirms with the new mode; the pump starts or stops about 3 s later.
    """
    value = int(FilterMode(mode))
    return Command("FilterBetriebsart", value, "FilterBetriebsart", value)


def set_filter_override(override: FilterOverride) -> Command:
    """Switch the filter pump temporarily on or off, or back to the timer program.

    Only allowed while FilterBetriebsart is 2 (timer program).
    """
    value = int(FilterOverride(override))
    return Command(
        "FilterpumpeVoruebergehendSchalten",
        value,
        "FilterpumpeVoruebergehendSchalten",
        value,
        requires=(("FilterBetriebsart", 2),),
    )


# Every datapoint a command of this module writes. OspaClient.write refuses all others.
ALLOWED_DATAPOINTS = frozenset(
    {
        "TempSoll_1",
        "Uws1SchwimmbeckenEin",
        "AppLichtSzene",
        "FilterBetriebsart",
        "FilterpumpeVoruebergehendSchalten",
    }
)
