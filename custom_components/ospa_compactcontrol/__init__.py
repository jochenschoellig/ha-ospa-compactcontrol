"""The Ospa-CompactControl Web S integration: the pool controller's local WebSocket API."""

from homeassistant.const import (
    CONF_HOST,
    CONF_PASSWORD,
    CONF_PORT,
    EVENT_HOMEASSISTANT_STOP,
    Platform,
)
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryNotReady
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .const import DEFAULT_PORT, REFRESH_INTERVAL
from .coordinator import OspaConfigEntry, OspaCoordinator
from .ospa import OspaAuthError, OspaClient, OspaConnectionError

PLATFORMS = [Platform.BINARY_SENSOR, Platform.SENSOR]


async def async_setup_entry(hass: HomeAssistant, entry: OspaConfigEntry) -> bool:
    """Connect to the controller and set up the entities."""
    client = OspaClient(
        entry.data[CONF_HOST],
        entry.data.get(CONF_PASSWORD, ""),
        port=entry.data.get(CONF_PORT, DEFAULT_PORT),
        session=async_get_clientsession(hass),
        refresh_interval=REFRESH_INTERVAL,
    )
    coordinator = OspaCoordinator(hass, entry, client)
    try:
        await coordinator.async_start()
    except OspaAuthError as err:
        raise ConfigEntryAuthFailed(str(err)) from err
    except OspaConnectionError as err:
        raise ConfigEntryNotReady(str(err)) from err
    entry.runtime_data = coordinator
    entry.async_on_unload(coordinator.async_stop)
    entry.async_on_unload(
        hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, coordinator.async_stop)
    )
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: OspaConfigEntry) -> bool:
    """Remove the entities; the connection closes afterwards."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
