"""Sensors and binary sensors with the simulator's values."""

import asyncio
from datetime import datetime, time, timedelta
from unittest.mock import patch

import pytest
from homeassistant.const import STATE_OFF, STATE_ON, STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant.common import MockConfigEntry

from custom_components.ospa_compactcontrol.const import DOMAIN
from custom_components.ospa_compactcontrol.ospa import FilterOverride, set_filter_override

pytestmark = pytest.mark.usefixtures("socket_enabled")

# The simulator's installation is called "Schwimmbad", which names the entities.
WATER_TEMPERATURE = "sensor.schwimmbad_water_temperature"
PH = "sensor.schwimmbad_ph"
FILTER_PUMP = "binary_sensor.schwimmbad_filter_pump"
FAULT = "binary_sensor.schwimmbad_fault"
SETTLING = "binary_sensor.schwimmbad_water_values_settling"
FILTER_MODE = "sensor.schwimmbad_filter_mode"
BACKWASH = "binary_sensor.schwimmbad_filter_backwash"
PROGRAM = "calendar.schwimmbad_filter_program"
NEXT_START = "sensor.schwimmbad_filter_pump_next_start"
RUNS_UNTIL = "sensor.schwimmbad_filter_pump_runs_until"


async def setup(hass: HomeAssistant, data: dict) -> MockConfigEntry:
    entry = MockConfigEntry(domain=DOMAIN, data=data)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def unload(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()


async def wait_for_state(hass: HomeAssistant, entity_id: str, check) -> None:
    async with asyncio.timeout(5):
        while not check(hass.states.get(entity_id)):
            await asyncio.sleep(0.05)


async def test_winter_water_values_unavailable(
    hass: HomeAssistant, simulator, mock_entry_data
) -> None:
    entry = await setup(hass, mock_entry_data(simulator()))
    assert hass.states.get(WATER_TEMPERATURE).state == STATE_UNAVAILABLE
    assert hass.states.get(PH).state == STATE_UNAVAILABLE
    assert hass.states.get(FILTER_PUMP).state == STATE_OFF
    assert hass.states.get(FAULT).state == STATE_OFF
    assert hass.states.get("sensor.schwimmbad_target_ph").state not in (STATE_UNAVAILABLE, None)
    await unload(hass, entry)


async def test_summer_water_values(hass: HomeAssistant, simulator, mock_entry_data) -> None:
    entry = await setup(hass, mock_entry_data(simulator(summer=True)))
    temperature = hass.states.get(WATER_TEMPERATURE)
    assert temperature.attributes["unit_of_measurement"] == "°C"
    assert 20 < float(temperature.state) < 30
    assert 6 < float(hass.states.get(PH).state) < 8
    assert hass.states.get(FILTER_PUMP).state == STATE_ON
    # Connected to a running pump: its start was not observed, so no settling hint.
    assert hass.states.get(SETTLING).state == STATE_OFF
    await unload(hass, entry)


async def test_pump_start_makes_water_values_available(
    hass: HomeAssistant, simulator, mock_entry_data
) -> None:
    entry = await setup(hass, mock_entry_data(simulator()))
    assert hass.states.get(SETTLING).state == STATE_OFF
    # The integration itself sends no commands yet; switch the simulated pump through the client.
    await entry.runtime_data.client.write(set_filter_override(FilterOverride.ON))
    await wait_for_state(hass, FILTER_PUMP, lambda s: s.state == STATE_ON)
    await wait_for_state(hass, WATER_TEMPERATURE, lambda s: s.state != STATE_UNAVAILABLE)
    # The values are shown while they settle, and the hint says so.
    await wait_for_state(hass, SETTLING, lambda s: s.state == STATE_ON)
    assert hass.states.get(WATER_TEMPERATURE).state != STATE_UNAVAILABLE
    await unload(hass, entry)


async def test_filter_mode(hass: HomeAssistant, simulator, mock_entry_data) -> None:
    entry = await setup(hass, mock_entry_data(simulator()))
    state = hass.states.get(FILTER_MODE)
    assert state.state == "program"
    assert state.attributes["options"] == ["on", "off", "program"]
    # The simulator cannot change the mode; set it like a push from the controller's display.
    coordinator = entry.runtime_data
    for value, option in ((1, "off"), (0, "on"), (7, STATE_UNKNOWN)):
        coordinator.client.state["FilterBetriebsart"] = value
        coordinator._on_state({"FilterBetriebsart": value})
        await hass.async_block_till_done()
        assert hass.states.get(FILTER_MODE).state == option
    await unload(hass, entry)


async def test_disconnect_makes_entities_unavailable(
    hass: HomeAssistant, simulator, mock_entry_data
) -> None:
    sim = simulator()
    entry = await setup(hass, mock_entry_data(sim))
    sim.stop()
    await wait_for_state(hass, FILTER_PUMP, lambda s: s.state == STATE_UNAVAILABLE)
    assert hass.states.get(SETTLING).state == STATE_UNAVAILABLE
    await unload(hass, entry)


async def test_entities_and_registry(
    hass: HomeAssistant, entity_registry: er.EntityRegistry, simulator, mock_entry_data
) -> None:
    entry = await setup(hass, mock_entry_data(simulator()))
    entries = er.async_entries_for_config_entry(entity_registry, entry.entry_id)
    keys = {e.unique_id.removeprefix(f"{entry.entry_id}_") for e in entries}
    assert {"water_temperature", "ph", "redox", "chlorine", "any_fault", "ph_minus_empty"} <= keys
    assert "gutter_cleaning" not in keys  # the simulated installation has no surge tank
    rare = entity_registry.async_get("binary_sensor.schwimmbad_electrolysis_2_fault")
    assert rare.disabled_by is er.RegistryEntryDisabler.INTEGRATION
    await unload(hass, entry)


async def test_target_redox_only_with_redox_control(
    hass: HomeAssistant, entity_registry: er.EntityRegistry, simulator, mock_entry_data
) -> None:
    """The simulated installation has no redox control: no target redox, also no stale one."""
    entry = MockConfigEntry(domain=DOMAIN, data=mock_entry_data(simulator()))
    entry.add_to_hass(hass)
    stale = entity_registry.async_get_or_create(
        "sensor", DOMAIN, f"{entry.entry_id}_target_redox", config_entry=entry
    )
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entity_registry.async_get(stale.entity_id) is None
    assert hass.states.get("sensor.schwimmbad_redox") is not None
    await unload(hass, entry)


async def test_reloads_when_redox_control_changes(
    hass: HomeAssistant, simulator, mock_entry_data
) -> None:
    """Switching redox control on at the controller changes which entities exist."""
    entry = await setup(hass, mock_entry_data(simulator()))
    client = entry.runtime_data.client
    with patch.object(hass.config_entries, "async_schedule_reload") as reload:
        # A value that did not change does not reload.
        client._handle({"m_Redoxregelung": False})
        reload.assert_not_called()
        client._handle({"m_Redoxregelung": True})
        reload.assert_called_once_with(entry.entry_id)
    await unload(hass, entry)


async def test_backwash(hass: HomeAssistant, simulator, mock_entry_data) -> None:
    """The simulated pump runs; the controller makes the values invalid as for a backwash."""
    entry = await setup(hass, mock_entry_data(simulator(summer=True)))
    await wait_for_state(hass, FILTER_PUMP, lambda s: s.state == STATE_ON)
    assert hass.states.get(BACKWASH).state == STATE_OFF
    client = entry.runtime_data.client
    client._handle({"m_WasserwerteGueltig": False})
    await hass.async_block_till_done()
    assert hass.states.get(BACKWASH).state == STATE_ON
    assert hass.states.get(WATER_TEMPERATURE).state == STATE_UNAVAILABLE
    client._handle({"m_WasserwerteGueltig": True})
    await hass.async_block_till_done()
    assert hass.states.get(BACKWASH).state == STATE_OFF
    assert hass.states.get(SETTLING).state == STATE_OFF
    await unload(hass, entry)


def local_day(days: int) -> datetime:
    """Local midnight, `days` from today."""
    today = dt_util.now().date()
    return datetime.combine(today + timedelta(days=days), time(), dt_util.get_default_time_zone())


async def test_filter_program_calendar(hass: HomeAssistant, simulator, mock_entry_data) -> None:
    """The simulator's program runs the pump daily 12:00-16:00."""
    entry = await setup(hass, mock_entry_data(simulator()))
    state = hass.states.get(PROGRAM)
    assert state.attributes["message"] == "Filter pump"
    response = await hass.services.async_call(
        "calendar",
        "get_events",
        {"entity_id": PROGRAM, "start_date_time": local_day(1), "end_date_time": local_day(3)},
        blocking=True,
        return_response=True,
    )
    events = response[PROGRAM]["events"]
    assert [(e["start"], e["end"], e["summary"]) for e in events] == [
        (
            (local_day(d) + timedelta(hours=12)).isoformat(),
            (local_day(d) + timedelta(hours=16)).isoformat(),
            "Filter pump",
        )
        for d in (1, 2)
    ]
    await unload(hass, entry)


async def test_filter_program_unavailable_without_program(
    hass: HomeAssistant, simulator, mock_entry_data
) -> None:
    entry = await setup(hass, mock_entry_data(simulator()))
    coordinator = entry.runtime_data
    coordinator.client.state["FilterLaufzeiten"] = "unknown"
    coordinator._on_state({"FilterLaufzeiten": "unknown"})
    await hass.async_block_till_done()
    assert hass.states.get(PROGRAM).state == STATE_UNAVAILABLE
    await unload(hass, entry)


async def test_filter_pump_times(hass: HomeAssistant, simulator, mock_entry_data) -> None:
    entry = await setup(hass, mock_entry_data(simulator()))
    # Stopped in the timer program: the next start at 12:00, today or tomorrow.
    noon = local_day(0) + timedelta(hours=12)
    expected = noon if dt_util.now() < noon else noon + timedelta(days=1)
    assert dt_util.parse_datetime(hass.states.get(NEXT_START).state) == expected
    assert hass.states.get(RUNS_UNTIL).state == STATE_UNKNOWN

    # A program with a run from an hour ago to an hour from now, pushed like a change on the
    # display; the pump then runs by the program until its end.
    coordinator = entry.runtime_data
    now = dt_util.now()
    start = max(now - timedelta(hours=1), local_day(0))
    end = min(now + timedelta(hours=1), local_day(1))
    seconds = [int((x - local_day(0)).total_seconds()) for x in (start, end)]
    program = [seconds[0], seconds[1], 254, 0, 0, 0, 0, 0, 0, 2]
    changes = {"FilterLaufzeiten": program, "FilteranlageBetrieb": True}
    coordinator.client.state.update(changes)
    coordinator._on_state(changes)
    await hass.async_block_till_done()
    assert hass.states.get(NEXT_START).state == STATE_UNKNOWN
    assert dt_util.parse_datetime(hass.states.get(RUNS_UNTIL).state) == local_day(0) + timedelta(
        seconds=seconds[1]
    )

    # Outside the timer program the program decides nothing.
    changes = {"FilterBetriebsart": 0}
    coordinator.client.state.update(changes)
    coordinator._on_state(changes)
    await hass.async_block_till_done()
    assert hass.states.get(RUNS_UNTIL).state == STATE_UNKNOWN
    await unload(hass, entry)


async def test_filter_program_in_german(hass: HomeAssistant, simulator, mock_entry_data) -> None:
    hass.config.language = "de"
    entry = await setup(hass, mock_entry_data(simulator()))
    # German entity names give German entity ids, too.
    [state] = hass.states.async_all("calendar")
    assert state.attributes["message"] == "Filterpumpe"
    await unload(hass, entry)
