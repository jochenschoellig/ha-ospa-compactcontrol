"""Keeps the one connection to the controller and tells entities about changes."""

import time
from collections.abc import Callable
from datetime import datetime
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import CALLBACK_TYPE, HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.device_registry import CONNECTION_NETWORK_MAC, DeviceInfo
from homeassistant.helpers.event import async_call_later

from .const import CONF_CONTROLS, DEFAULT_NAME, DOMAIN, MANUFACTURER, MODEL
from .ospa import (
    BY_KEY,
    BackwashTracker,
    Command,
    OspaClient,
    OspaCommandNotAllowedError,
    OspaCommandTimeoutError,
    OspaNotConnectedError,
    SettlingTracker,
)
from .ospa.settling import WATCHED as SETTLING_INPUTS

type OspaConfigEntry = ConfigEntry[OspaCoordinator]

# Listeners watching this name are updated when `water_values_settling` changes. It is derived
# by the integration, not a datapoint of the controller.
SETTLING = "water_values_settling"
# The same for `filter_backwash`, derived from the water values and the pump.
BACKWASH = "filter_backwash"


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
        self.backwash = BackwashTracker()
        self._settling = SettlingTracker(backwash=self.backwash)
        self._cancel_settling_check: CALLBACK_TYPE | None = None
        # Datapoints that decided which entities exist, with the value they had then.
        self._equipment: dict[str, bool] = {}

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
    def controls_enabled(self) -> bool:
        """True if the user allowed this entry to switch equipment (option, off by default)."""
        return bool(self.entry.options.get(CONF_CONTROLS, False))

    async def async_write(self, command: Command) -> None:
        """Send a command and wait for the controller's confirmation.

        Refused unless controls are allowed: the control entities only exist then, and this
        check keeps any other caller from switching equipment on a read-only entry.
        """
        if not self.controls_enabled:
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="controls_not_allowed"
            )
        try:
            await self.client.write(command)
        except OspaNotConnectedError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="not_connected"
            ) from err
        except OspaCommandNotAllowedError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="command_not_allowed",
                translation_placeholders={"reason": str(err)},
            ) from err
        except OspaCommandTimeoutError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="not_confirmed"
            ) from err

    @property
    def device_info(self) -> DeviceInfo:
        """The device of this config entry."""
        # The MAC address is known only for entries found by DHCP or updated by it later.
        # Passed when DeviceInfo is created: setting an item afterwards is deprecated, as
        # DeviceInfo becomes a dataclass.
        mac = self.entry.unique_id
        connections = {"connections": {(CONNECTION_NETWORK_MAC, mac)}} if mac else {}
        return DeviceInfo(
            identifiers={(DOMAIN, self.entry.entry_id)},
            manufacturer=MANUFACTURER,
            model=MODEL,
            name=self.client.get("installation_name") or DEFAULT_NAME,
            configuration_url=f"http://{self.client.host}/",
            **connections,
        )

    @callback
    def has(self, key: str) -> bool:
        """True if the boolean datapoint `key` (English key) is true, e.g. `has_light`.

        For deciding which entities to create. When such a datapoint changes later, for example
        when redox control is switched on at the controller, the entry is reloaded.
        """
        value = self.client.get(key) is True
        self._equipment[BY_KEY[key].name] = value
        return value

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
        if any(
            name in changes and changes[name] is not None and (changes[name] is True) != value
            for name, value in self._equipment.items()
        ):
            self._equipment.clear()
            self.hass.config_entries.async_schedule_reload(self.entry.entry_id)
            return
        self._dispatch(changes)
        if not SETTLING_INPUTS.isdisjoint(changes):
            backwash = self.backwash.running
            self._settling.observe(self.client.state, time.monotonic())
            if self.backwash.running != backwash:
                self._dispatch(frozenset({BACKWASH}))
            self._check_settling()

    @callback
    def _on_connection(self, connected: bool) -> None:
        if not connected:
            # A pump start may be missed while disconnected: start over.
            self._settling.reset()  # resets the backwash tracker too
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
