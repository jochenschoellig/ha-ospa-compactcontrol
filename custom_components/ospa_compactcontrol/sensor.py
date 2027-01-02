"""Water values, their targets, the filter mode and the pump times of the timer program."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import Platform, UnitOfElectricPotential, UnitOfTemperature
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.event import async_track_point_in_time
from homeassistant.util import dt as dt_util

from .coordinator import OspaConfigEntry, OspaCoordinator
from .entity import OspaEntity, OspaEntityDescription, async_remove_missing
from .ospa import schedule

MILLIGRAMS_PER_LITER = "mg/L"

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class OspaSensorEntityDescription(OspaEntityDescription, SensorEntityDescription):
    """A sensor for one datapoint."""


SENSORS: tuple[OspaSensorEntityDescription, ...] = (
    OspaSensorEntityDescription(
        key="water_temperature",
        device_class=SensorDeviceClass.TEMPERATURE,
        native_unit_of_measurement=UnitOfTemperature.CELSIUS,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        water_value=True,
    ),
    OspaSensorEntityDescription(
        key="ph",
        device_class=SensorDeviceClass.PH,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=2,
        water_value=True,
    ),
    OspaSensorEntityDescription(
        key="redox",
        native_unit_of_measurement=UnitOfElectricPotential.MILLIVOLT,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=0,
        water_value=True,
    ),
    OspaSensorEntityDescription(
        key="chlorine",
        native_unit_of_measurement=MILLIGRAMS_PER_LITER,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=2,
        water_value=True,
    ),
    OspaSensorEntityDescription(
        key="target_ph",
        device_class=SensorDeviceClass.PH,
        suggested_display_precision=2,
    ),
    OspaSensorEntityDescription(
        key="target_redox",
        native_unit_of_measurement=UnitOfElectricPotential.MILLIVOLT,
        suggested_display_precision=0,
        exists_with="redox_control",
    ),
    OspaSensorEntityDescription(
        key="target_chlorine",
        native_unit_of_measurement=MILLIGRAMS_PER_LITER,
        suggested_display_precision=2,
    ),
)

# FilterBetriebsart, set on the controller's display or, with controls allowed, through the select.
# See the API repository, docs/behavior.md, "Filter mode".
FILTER_MODES = {0: "on", 1: "off", 2: "program"}

# Derived by the integration from the timer program (ospa/schedule.py): not datapoints.
NEXT_START = "filter_pump_next_start"
RUNS_UNTIL = "filter_pump_runs_until"

FILTER_MODE = OspaSensorEntityDescription(
    key="filter_mode",
    device_class=SensorDeviceClass.ENUM,
    options=list(FILTER_MODES.values()),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: OspaConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the sensors of a controller."""
    coordinator = entry.runtime_data
    async_remove_missing(hass, coordinator, Platform.SENSOR, SENSORS)
    async_add_entities(
        [
            *(
                OspaSensor(coordinator, description)
                for description in SENSORS
                if OspaEntity.exists(coordinator, description)
            ),
            OspaFilterModeSensor(coordinator, FILTER_MODE),
            OspaFilterPumpTimeSensor(coordinator, NEXT_START, schedule.pump_starts),
            OspaFilterPumpTimeSensor(coordinator, RUNS_UNTIL, schedule.pump_runs_until),
        ]
    )


class OspaSensor(OspaEntity, SensorEntity):
    """A numeric datapoint."""

    entity_description: OspaSensorEntityDescription

    @property
    def native_value(self) -> Any:
        """The value as the controller reports it."""
        return self.value


class OspaFilterModeSensor(OspaEntity, SensorEntity):
    """On, off or the timer program, as set on the controller's display."""

    entity_description: OspaSensorEntityDescription

    @property
    def native_value(self) -> str | None:
        """The mode; None for a value the API documentation does not know."""
        return FILTER_MODES.get(self.value)


class OspaFilterPumpTimeSensor(SensorEntity):
    """When the timer program starts the stopped pump, or stops the running one.

    Unknown outside the timer program, and when the program does not decide it.
    """

    _attr_has_entity_name = True
    _attr_should_poll = False
    _attr_device_class = SensorDeviceClass.TIMESTAMP

    def __init__(
        self,
        coordinator: OspaCoordinator,
        key: str,
        compute: Callable[..., datetime | None],
    ) -> None:
        """Set up the entity; `compute` is pump_starts or pump_runs_until from ospa/schedule.py."""
        self.coordinator = coordinator
        self._compute = compute
        self._attr_translation_key = key
        self._attr_unique_id = f"{coordinator.entry.entry_id}_{key}"
        self._attr_device_info = coordinator.device_info
        self._cancel_check: Callable[[], None] | None = None

    @property
    def available(self) -> bool:
        """Unavailable while disconnected."""
        return self.coordinator.client.connected

    @property
    def native_value(self) -> datetime | None:
        """The time, from the program and the controller's current state."""
        return self._compute(
            self.coordinator.client.state, dt_util.now(), dt_util.get_default_time_zone()
        )

    @callback
    def _async_write_ha_state(self) -> None:
        """Write the state, and look again shortly after the time passed.

        Usually the pump starting or stopping updates the sensor; this covers a pump that
        did not follow the program.
        """
        super()._async_write_ha_state()
        if self._cancel_check:
            self._cancel_check()
            self._cancel_check = None
        if self.available and (value := self.native_value) is not None:
            self._cancel_check = async_track_point_in_time(
                self.hass, self._check, value + timedelta(minutes=1)
            )

    @callback
    def _check(self, _now: datetime) -> None:
        self._cancel_check = None
        self.async_write_ha_state()

    async def async_added_to_hass(self) -> None:
        """Follow the program, the mode, the pump and the override."""
        self.async_on_remove(
            self.coordinator.async_add_listener(schedule.WATCHED, self.async_write_ha_state)
        )

    async def async_will_remove_from_hass(self) -> None:
        """Stop looking again."""
        if self._cancel_check:
            self._cancel_check()
            self._cancel_check = None
