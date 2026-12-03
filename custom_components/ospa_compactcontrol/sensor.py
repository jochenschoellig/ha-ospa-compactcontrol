"""Water values and their targets."""

from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import UnitOfElectricPotential, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import OspaConfigEntry
from .entity import OspaEntity, OspaEntityDescription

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
        available_with="redox_control",
    ),
    OspaSensorEntityDescription(
        key="target_chlorine",
        native_unit_of_measurement=MILLIGRAMS_PER_LITER,
        suggested_display_precision=2,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: OspaConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the sensors of a controller."""
    coordinator = entry.runtime_data
    async_add_entities(
        OspaSensor(coordinator, description)
        for description in SENSORS
        if OspaEntity.exists(coordinator, description)
    )


class OspaSensor(OspaEntity, SensorEntity):
    """A numeric datapoint."""

    entity_description: OspaSensorEntityDescription

    @property
    def native_value(self) -> Any:
        """The value as the controller reports it."""
        return self.value
