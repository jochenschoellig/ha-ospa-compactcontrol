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
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.typing import ConfigType

from .const import DEFAULT_PORT, DOMAIN, REFRESH_INTERVAL
from .coordinator import OspaConfigEntry, OspaCoordinator
from .ospa import OspaAuthError, OspaClient, OspaConnectionError
from .services import async_setup_services

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

# The light, number and select platforms add entities only if the option allows controls.
PLATFORMS = [
    Platform.BINARY_SENSOR,
    Platform.CALENDAR,
    Platform.LIGHT,
    Platform.NUMBER,
    Platform.SELECT,
    Platform.SENSOR,
]


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the actions once, independent of the config entries."""
    async_setup_services(hass)
    return True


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
