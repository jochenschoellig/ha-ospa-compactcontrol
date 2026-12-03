"""Diagnostics leave out address, password and the installation name."""

import pytest
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.ospa_compactcontrol.const import DOMAIN
from custom_components.ospa_compactcontrol.diagnostics import (
    async_get_config_entry_diagnostics,
)

pytestmark = pytest.mark.usefixtures("enable_custom_integrations", "socket_enabled")


async def test_diagnostics(hass: HomeAssistant, simulator, mock_entry_data) -> None:
    entry = MockConfigEntry(
        domain=DOMAIN, data=mock_entry_data(simulator(password="secret"), "secret")
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    result = await async_get_config_entry_diagnostics(hass, entry)
    assert result["entry"]["host"] == "**REDACTED**"
    assert result["entry"]["password"] == "**REDACTED**"
    assert result["state"]["Anlagenname"] == "**REDACTED**"
    assert result["connected"] is True
    assert len(result["state"]) == 77
    await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
