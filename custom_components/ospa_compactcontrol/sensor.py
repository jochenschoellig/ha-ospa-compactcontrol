"""Water values, their targets and the filter mode."""

from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import Platform, UnitOfElectricPotential, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import OspaConfigEntry
from .entity import OspaEntity, OspaEntityDescription, async_remove_missing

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
