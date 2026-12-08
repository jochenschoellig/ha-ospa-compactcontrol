"""Diagnostics: what the controller reports, without address, password or names."""

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_HOST, CONF_PASSWORD
from homeassistant.core import HomeAssistant

from .coordinator import OspaConfigEntry
from .ospa import API_VERSION, BY_KEY

TO_REDACT = {CONF_HOST, CONF_PASSWORD, BY_KEY["installation_name"].name}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: OspaConfigEntry
) -> dict[str, Any]:
    """Return the diagnostics of a config entry."""
    client = entry.runtime_data.client
    return {
        "entry": async_redact_data(dict(entry.data), TO_REDACT),
        "options": dict(entry.options),
        "has_unique_id": entry.unique_id is not None,
        "connected": client.connected,
        "water_values_settling": entry.runtime_data.water_values_settling,
        "api_version": API_VERSION,
        "state": async_redact_data(dict(client.state), TO_REDACT),
    }
