"""Setting up and unloading a config entry against the simulator."""

import asyncio

import pytest
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from pytest_homeassistant.common import MockConfigEntry

from custom_components.ospa_compactcontrol.const import DOMAIN

from .conftest import _free_port

pytestmark = pytest.mark.usefixtures("socket_enabled")


async def test_setup_and_unload(hass: HomeAssistant, simulator, mock_entry_data) -> None:
    entry = MockConfigEntry(domain=DOMAIN, data=mock_entry_data(simulator()))
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED
    client = entry.runtime_data.client
    assert client.connected

    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.NOT_LOADED
    assert not client.connected


async def test_not_ready_without_controller(hass: HomeAssistant) -> None:
    entry = MockConfigEntry(
        domain=DOMAIN, data={"host": "127.0.0.1", "password": "", "port": _free_port()}
    )
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.SETUP_RETRY


async def test_wrong_password_starts_reauth(
    hass: HomeAssistant, simulator, mock_entry_data
) -> None:
    sim = simulator(password="secret")
    entry = MockConfigEntry(domain=DOMAIN, data=mock_entry_data(sim, "wrong"))
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.SETUP_ERROR
    flows = hass.config_entries.flow.async_progress()
    assert [flow["context"]["source"] for flow in flows] == ["reauth"]


async def test_password_refused_after_connection_loss_starts_reauth(
    hass: HomeAssistant, simulator, mock_entry_data
) -> None:
    """The connection drops, then the controller refuses the password: ask for it again."""
    sim = simulator()
    entry = MockConfigEntry(domain=DOMAIN, data=mock_entry_data(sim))
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    client = entry.runtime_data.client
    client._reconnect_delays = (0.1,)

    sim.args += ["--password", "secret"]
    await hass.async_add_executor_job(sim.restart)
    async with asyncio.timeout(5):
        while not hass.config_entries.flow.async_progress():
            await asyncio.sleep(0.05)
    assert client.auth_failed
    flows = hass.config_entries.flow.async_progress()
    assert [flow["context"]["source"] for flow in flows] == ["reauth"]
    assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.parametrize("mac", [None, "aa:bb:cc:dd:ee:ff"])
async def test_device_info(
    hass: HomeAssistant, simulator, mock_entry_data, mac: str | None
) -> None:
    """The MAC address is a connection of the device only when the entry knows it."""
    entry = MockConfigEntry(domain=DOMAIN, data=mock_entry_data(simulator()), unique_id=mac)
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    # Checked in the device registry: it reads DeviceInfo as a TypedDict and as a dataclass.
    [device] = dr.async_entries_for_config_entry(dr.async_get(hass), entry.entry_id)
    assert device.identifiers == {(DOMAIN, entry.entry_id)}
    expected = {(dr.CONNECTION_NETWORK_MAC, mac)} if mac else set()
    assert device.connections == expected
