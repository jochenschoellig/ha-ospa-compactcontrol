"""Keeps the one connection to the controller and tells entities about changes."""

from collections.abc import Callable
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.helpers.device_registry import CONNECTION_NETWORK_MAC, DeviceInfo

from .const import DEFAULT_NAME, DOMAIN, MANUFACTURER, MODEL
from .ospa import OspaClient

type OspaConfigEntry = ConfigEntry[OspaCoordinator]


class OspaCoordinator:
    """Owns the client of one config entry.

    The controller pushes only the datapoints that changed, so entities subscribe to the
    datapoints they show and are only updated when one of those arrives, or when the
    connection status changes.
    """

    def __init__(self, hass: HomeAssistant, entry: OspaConfigEntry, client: OspaClient) -> None:
        """Set up the coordinator; `async_start` connects."""
        self.hass = hass
        self.entry = entry
        self.client = client
        self._listeners: list[tuple[frozenset[str], CALLBACK_TYPE]] = []
        self._remove_client_listeners: list[Callable[[], None]] = []

    async def async_start(self) -> None:
        """Connect and read the full state. Raises the client's errors."""
        self._remove_client_listeners = [
            self.client.add_state_listener(self._on_state),
            self.client.add_connection_listener(self._on_connection),
        ]
        await self.client.connect()

    async def async_stop(self, *_: Any) -> None:
        """Close the connection: the controller accepts only four."""
        for remove in self._remove_client_listeners:
            remove()
        self._remove_client_listeners = []
        await self.client.close()

    @property
    def device_info(self) -> DeviceInfo:
        """The device of this config entry."""
        info = DeviceInfo(
            identifiers={(DOMAIN, self.entry.entry_id)},
            manufacturer=MANUFACTURER,
            model=MODEL,
            name=self.client.get("installation_name") or DEFAULT_NAME,
            configuration_url=f"http://{self.client.host}/",
        )
        if self.entry.unique_id:
            info["connections"] = {(CONNECTION_NETWORK_MAC, self.entry.unique_id)}
        return info

    @callback
    def async_add_listener(
        self, datapoints: frozenset[str], update: CALLBACK_TYPE
    ) -> CALLBACK_TYPE:
        """Call `update` when one of `datapoints` (German names) or the connection changes."""
        listener = (datapoints, update)
        self._listeners.append(listener)

        @callback
        def remove() -> None:
            self._listeners.remove(listener)

        return remove

    @callback
    def _on_state(self, changes: dict[str, Any]) -> None:
        for datapoints, update in list(self._listeners):
            if not datapoints.isdisjoint(changes):
                update()

    @callback
    def _on_connection(self, connected: bool) -> None:
        for _, update in list(self._listeners):
            update()
        if not connected and self.client.auth_failed:
            self.entry.async_start_reauth(self.hass)
