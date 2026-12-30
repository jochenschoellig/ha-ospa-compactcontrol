"""The closed list of commands."""

import pytest

from custom_components.ospa_compactcontrol.ospa import (
    FilterMode,
    FilterOverride,
    OspaCommandNotAllowedError,
    save_light_scene,
    select_light_scene,
    set_filter_mode,
    set_filter_override,
    set_light,
    set_target_temperature,
)
from custom_components.ospa_compactcontrol.ospa.commands import ALLOWED_DATAPOINTS


@pytest.mark.parametrize(
    ("celsius", "sent"),
    [(28.2, 28.2), (28, 28.0), (28.25, 28.2), (28.31, 28.4), (3, 3.0), (38, 38.0)],
)
def test_target_temperature_on_the_grid(celsius: float, sent: float) -> None:
    command = set_target_temperature(celsius)
    assert command.datapoint == "TempSoll_1"
    assert command.value == sent
    assert command.is_confirmed_by(sent)


def test_target_temperature_confirmed_by_integer_and_float() -> None:
    assert set_target_temperature(28).is_confirmed_by(28)
    assert set_target_temperature(28).is_confirmed_by(28.0)
    assert not set_target_temperature(28).is_confirmed_by(28.2)


@pytest.mark.parametrize("celsius", [2.9, 38.1, -1])
def test_target_temperature_out_of_range(celsius: float) -> None:
    with pytest.raises(ValueError, match="outside"):
        set_target_temperature(celsius)


def test_light_needs_a_light() -> None:
    command = set_light(True)
    command.check({"LichtVorhanden": True})
    with pytest.raises(OspaCommandNotAllowedError):
        command.check({"LichtVorhanden": False})
    assert command.is_confirmed_by(True)
    assert not command.is_confirmed_by(1)


def test_light_scene() -> None:
    command = select_light_scene(4)
    assert command.value == [4, 1, 0, 0, 0, 0, 0, 0]
    assert command.confirm == "LichtSzene"
    assert command.is_confirmed_by(4)
    with pytest.raises(OspaCommandNotAllowedError):
        command.check({"DmxLichtsteuerungVorhanden": False})
    for invalid in (-1, True, 1.5):
        with pytest.raises(ValueError, match="invalid light scene"):
            select_light_scene(invalid)


def test_filter_override_only_in_timer_mode() -> None:
    command = set_filter_override(FilterOverride.ON)
    assert command.value == 1
    command.check({"FilterBetriebsart": 2})
    with pytest.raises(OspaCommandNotAllowedError):
        command.check({"FilterBetriebsart": 1})


@pytest.mark.parametrize("mode", list(FilterMode))
def test_filter_mode(mode: FilterMode) -> None:
    command = set_filter_mode(mode)
    assert command.datapoint == "FilterBetriebsart"
    assert command.value == int(mode)
    assert command.is_confirmed_by(int(mode))
    assert not command.is_confirmed_by(True if mode == 1 else 1)
    # Allowed in every mode: it is how a client leaves on or off for the timer program.
    for current in FilterMode:
        command.check({"FilterBetriebsart": int(current)})
    assert command.datapoint in ALLOWED_DATAPOINTS
    with pytest.raises(ValueError, match="is not a valid FilterMode"):
        set_filter_mode(3)


def test_no_cover_command() -> None:
    assert "AppAbdeckung" not in ALLOWED_DATAPOINTS


def test_save_light_scene() -> None:
    command = save_light_scene(4, 36, 255, 80, 0)
    assert command.datapoint == "AppLichtSzene"
    assert command.value == [4, 3, 36, 255, 80, 0, 0, 0]
    assert command.is_confirmed_by([4, 0, 36, 255, 80, 0, 0, 0])
    assert not command.is_confirmed_by([4, 0, 36, 255, 81, 0, 0, 0])
    with pytest.raises(OspaCommandNotAllowedError):
        command.check({"DmxLichtsteuerungVorhanden": False})


def test_save_light_scene_color_change() -> None:
    command = save_light_scene(5, 238, 0, 255, 255, speed=177, color_change=True)
    assert command.value == [5, 3, 238, 0, 255, 255, 177, 1]


@pytest.mark.parametrize(
    ("scene", "values"),
    [
        (6, (0, 0, 0, 0)),
        (-1, (0, 0, 0, 0)),
        (True, (0, 0, 0, 0)),
        (0, (256, 0, 0, 0)),
        (0, (0, -1, 0, 0)),
    ],
)
def test_save_light_scene_out_of_range(scene: int, values: tuple[int, ...]) -> None:
    with pytest.raises(ValueError, match="light scene"):
        save_light_scene(scene, *values)
