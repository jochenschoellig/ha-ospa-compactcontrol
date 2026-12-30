"""Controls: only with the option, and only against the simulator."""

import asyncio

import pytest
import voluptuous as vol
from homeassistant.components.light import ATTR_EFFECT
from homeassistant.components.number import ATTR_VALUE
from homeassistant.components.select import ATTR_OPTION
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import ATTR_ENTITY_ID, STATE_OFF, STATE_ON, STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant.common import MockConfigEntry

from custom_components.ospa_compactcontrol.const import CONF_CONTROLS, DOMAIN
from custom_components.ospa_compactcontrol.ospa import set_light

from .test_entities import wait_for_state

pytestmark = pytest.mark.usefixtures("socket_enabled")

TARGET = "number.schwimmbad_target_temperature"
LIGHT = "light.schwimmbad_light"
OVERRIDE = "select.schwimmbad_filter_pump_override"
FILTER_MODE = "select.schwimmbad_filter_mode"
FILTER_PUMP = "binary_sensor.schwimmbad_filter_pump"
CONTROLS = (TARGET, LIGHT, OVERRIDE, FILTER_MODE)


async def setup(hass: HomeAssistant, data: dict, controls: bool) -> MockConfigEntry:
    entry = MockConfigEntry(domain=DOMAIN, data=data, options={CONF_CONTROLS: controls})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


async def unload(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()


async def test_no_controls_by_default(hass: HomeAssistant, simulator, mock_entry_data) -> None:
    entry = MockConfigEntry(domain=DOMAIN, data=mock_entry_data(simulator()))
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    for entity_id in CONTROLS:
        assert hass.states.get(entity_id) is None
    # Not even the coordinator sends a command.
    with pytest.raises(HomeAssistantError):
        await entry.runtime_data.async_write(set_light(True))
    await unload(hass, entry)


async def test_target_temperature(hass: HomeAssistant, simulator, mock_entry_data) -> None:
    entry = await setup(hass, mock_entry_data(simulator()), controls=True)
    state = hass.states.get(TARGET)
    assert float(state.state) == 5.0
    assert state.attributes["min"] == 3.0
    assert state.attributes["max"] == 38.0
    assert state.attributes["step"] == 0.2
    await hass.services.async_call(
        "number", "set_value", {ATTR_ENTITY_ID: TARGET, ATTR_VALUE: 29.1}, blocking=True
    )
    # Rounded to the controller's 0.2 °C grid and confirmed by it.
    assert float(hass.states.get(TARGET).state) == 29.2
    await unload(hass, entry)


async def test_light_and_scenes(hass: HomeAssistant, simulator, mock_entry_data) -> None:
    entry = await setup(hass, mock_entry_data(simulator()), controls=True)
    state = hass.states.get(LIGHT)
    assert state.state == STATE_OFF
    assert state.attributes["effect_list"][0] == "scene_1"
    await hass.services.async_call("light", "turn_on", {ATTR_ENTITY_ID: LIGHT}, blocking=True)
    state = hass.states.get(LIGHT)
    assert state.state == STATE_ON
    assert state.attributes[ATTR_EFFECT] == "scene_1"
    await hass.services.async_call(
        "light", "turn_on", {ATTR_ENTITY_ID: LIGHT, ATTR_EFFECT: "scene_5"}, blocking=True
    )
    assert hass.states.get(LIGHT).attributes[ATTR_EFFECT] == "scene_5"
    await hass.services.async_call("light", "turn_off", {ATTR_ENTITY_ID: LIGHT}, blocking=True)
    assert hass.states.get(LIGHT).state == STATE_OFF
    await unload(hass, entry)


async def test_scene_while_off_switches_on(hass: HomeAssistant, simulator, mock_entry_data) -> None:
    entry = await setup(hass, mock_entry_data(simulator()), controls=True)
    await hass.services.async_call(
        "light", "turn_on", {ATTR_ENTITY_ID: LIGHT, ATTR_EFFECT: "scene_2"}, blocking=True
    )
    state = hass.states.get(LIGHT)
    assert state.state == STATE_ON
    assert state.attributes[ATTR_EFFECT] == "scene_2"
    await unload(hass, entry)


async def test_filter_pump_override(hass: HomeAssistant, simulator, mock_entry_data) -> None:
    entry = await setup(hass, mock_entry_data(simulator()), controls=True)
    assert hass.states.get(OVERRIDE).state == "program"
    await hass.services.async_call(
        "select", "select_option", {ATTR_ENTITY_ID: OVERRIDE, ATTR_OPTION: "on"}, blocking=True
    )
    assert hass.states.get(OVERRIDE).state == "on"
    await wait_for_state(hass, FILTER_PUMP, lambda s: s.state == STATE_ON)
    await hass.services.async_call(
        "select", "select_option", {ATTR_ENTITY_ID: OVERRIDE, ATTR_OPTION: "off"}, blocking=True
    )
    assert hass.states.get(OVERRIDE).state == "off"
    await wait_for_state(hass, FILTER_PUMP, lambda s: s.state == STATE_OFF)
    await unload(hass, entry)


async def test_filter_mode(hass: HomeAssistant, simulator, mock_entry_data) -> None:
    """On, off and back to the timer program; the override only exists in the timer program."""
    entry = await setup(hass, mock_entry_data(simulator()), controls=True)
    assert hass.states.get(FILTER_MODE).state == "program"
    assert hass.states.get(FILTER_PUMP).state == STATE_OFF

    async def select(option: str) -> None:
        await hass.services.async_call(
            "select",
            "select_option",
            {ATTR_ENTITY_ID: FILTER_MODE, ATTR_OPTION: option},
            blocking=True,
        )
        assert hass.states.get(FILTER_MODE).state == option
        assert hass.states.get("sensor.schwimmbad_filter_mode").state == option

    await select("on")
    await wait_for_state(hass, FILTER_PUMP, lambda s: s.state == STATE_ON)
    assert hass.states.get(OVERRIDE).state == STATE_UNAVAILABLE
    await select("off")
    await wait_for_state(hass, FILTER_PUMP, lambda s: s.state == STATE_OFF)
    assert hass.states.get(OVERRIDE).state == STATE_UNAVAILABLE
    await select("program")
    assert hass.states.get(OVERRIDE).state == "program"
    await unload(hass, entry)


async def test_unconfirmed_command_fails(hass: HomeAssistant, simulator, mock_entry_data) -> None:
    entry = await setup(hass, mock_entry_data(simulator(ignore_writes=True)), controls=True)
    with pytest.raises(HomeAssistantError, match="did not confirm"):
        await hass.services.async_call("light", "turn_on", {ATTR_ENTITY_ID: LIGHT}, blocking=True)
    assert hass.states.get(LIGHT).state == STATE_OFF
    await unload(hass, entry)


async def test_controls_unavailable_while_disconnected(
    hass: HomeAssistant, simulator, mock_entry_data
) -> None:
    sim = simulator()
    entry = await setup(hass, mock_entry_data(sim), controls=True)
    sim.stop()
    for entity_id in CONTROLS:
        await wait_for_state(hass, entity_id, lambda s: s.state == STATE_UNAVAILABLE)
    await unload(hass, entry)


async def test_options_add_and_remove_controls(
    hass: HomeAssistant, simulator, mock_entry_data
) -> None:
    entry = await setup(hass, mock_entry_data(simulator()), controls=False)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_CONTROLS: True}
    )
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED
    for entity_id in CONTROLS:
        assert hass.states.get(entity_id) is not None

    result = await hass.config_entries.options.async_init(entry.entry_id)
    await hass.config_entries.options.async_configure(result["flow_id"], {CONF_CONTROLS: False})
    await hass.async_block_till_done()
    registry = er.async_get(hass)
    for entity_id in CONTROLS:
        assert registry.async_get(entity_id) is None
        assert hass.states.get(entity_id) is None
    await unload(hass, entry)


async def test_save_light_scene(hass: HomeAssistant, simulator, mock_entry_data) -> None:
    entry = await setup(hass, mock_entry_data(simulator()), controls=True)
    client = entry.runtime_data.client
    await hass.services.async_call(
        DOMAIN,
        "save_light_scene",
        {
            ATTR_ENTITY_ID: LIGHT,
            "scene": "scene_3",
            "rgb_color": [255, 0, 0],
            "white": 20,
            "color_change": True,
            "speed": 100,
        },
        blocking=True,
    )
    assert client.state["AppLichtSzene"] == [2, 0, 255, 0, 0, 20, 100, 1]
    # Saving neither selects the scene nor switches the light on.
    state = hass.states.get(LIGHT)
    assert state.state == STATE_OFF
    assert client.state["LichtSzene"] == 0
    await unload(hass, entry)


async def test_save_light_scene_rejects_bad_values(
    hass: HomeAssistant, simulator, mock_entry_data
) -> None:
    entry = await setup(hass, mock_entry_data(simulator()), controls=True)
    with pytest.raises(vol.Invalid):
        await hass.services.async_call(
            DOMAIN,
            "save_light_scene",
            {ATTR_ENTITY_ID: LIGHT, "scene": "scene_7", "rgb_color": [255, 0, 0]},
            blocking=True,
        )
    with pytest.raises(vol.Invalid):
        await hass.services.async_call(
            DOMAIN,
            "save_light_scene",
            {ATTR_ENTITY_ID: LIGHT, "scene": "scene_1", "rgb_color": [256, 0, 0]},
            blocking=True,
        )
    await unload(hass, entry)


async def test_save_light_scene_needs_controls(
    hass: HomeAssistant, simulator, mock_entry_data
) -> None:
    """Without the option there is no light entity, so the action reaches nothing."""
    entry = await setup(hass, mock_entry_data(simulator()), controls=False)
    client = entry.runtime_data.client
    before = client.state["AppLichtSzene"]
    await hass.services.async_call(
        DOMAIN,
        "save_light_scene",
        {ATTR_ENTITY_ID: LIGHT, "scene": "scene_1", "rgb_color": [255, 0, 0]},
        blocking=True,
    )
    await asyncio.sleep(0.5)  # the simulator would confirm a save within 0.2 s
    assert client.state["AppLichtSzene"] == before
    await unload(hass, entry)
