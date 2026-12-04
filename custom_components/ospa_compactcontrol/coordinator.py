"""Keeps the one connection to the controller and tells entities about changes."""

import time
from collections.abc import Callable
from datetime import datetime
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.helpers.device_registry import CONNECTION_NETWORK_MAC, DeviceInfo
from homeassistant.helpers.event import async_call_later

from .const import DEFAULT_NAME, DOMAIN, MANUFACTURER, MODEL
from .ospa import OspaClient, SettlingTracker
from .ospa.settling import WATCHED as SETTLING_INPUTS

type OspaConfigEntry = ConfigEntry[OspaCoordinator]

# Listeners watching this name are updated when `water_values_settling` changes. It is derived
# by the integration, not a datapoint of the controller.
SETTLING = "water_values_settling"


class OspaCoordinator:
    """Owns the client of one config entry.

    The controller pushes only the datapoints that changed, so entities subscribe to the
    datapoints they show and are only updated when one of those arrives, or when the
    connection status changes. It also tracks whether the water values are still settling
    after a pump start.
    """

    def __init__(self, hass: HomeAssistant, entry: OspaConfigEntry, client: OspaClient) -> None:
        """Set up the coordinator; `async_start` connects."""
        self.hass = hass
        self.entry = entry
        self.client = client
        self._listeners: list[tuple[frozenset[str], CALLBACK_TYPE]] = []
        self._remove_client_listeners: list[Callable[[], None]] = []
        self.water_values_settling = False
        self._settling = SettlingTracker()
        self._cancel_settling_check: CALLBACK_TYPE | None = None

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
        self._stop_settling_check()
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
    def _dispatch(self, changes: dict[str, Any] | frozenset[str]) -> None:
        for datapoints, update in list(self._listeners):
            if not datapoints.isdisjoint(changes):
                update()

    @callback
    def _on_state(self, changes: dict[str, Any]) -> None:
        self._dispatch(changes)
        if not SETTLING_INPUTS.isdisjoint(changes):
            self._settling.observe(self.client.state, time.monotonic())
            self._check_settling()

    @callback
    def _on_connection(self, connected: bool) -> None:
        if not connected:
            # A pump start may be missed while disconnected: start over.
            self._settling.reset()
            self._stop_settling_check()
            self.water_values_settling = False
        for _, update in list(self._listeners):
            update()
        if not connected and self.client.auth_failed:
            self.entry.async_start_reauth(self.hass)

    @callback
    def _check_settling(self, _now: datetime | None = None) -> None:
        """Evaluate the rule; while settling, again every second, because settled means quiet."""
        if _now is not None:
            self._cancel_settling_check = None
        settling = self._settling.evaluate(time.monotonic())
        if settling != self.water_values_settling:
            self.water_values_settling = settling
            self._dispatch(frozenset({SETTLING}))
        if settling and self._cancel_settling_check is None:
            self._cancel_settling_check = async_call_later(self.hass, 1, self._check_settling)

    @callback
    def _stop_settling_check(self) -> None:
        if self._cancel_settling_check is not None:
            self._cancel_settling_check()
            self._cancel_settling_check = None
