"""Operating states, faults and warnings."""

from dataclasses import dataclass

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import OspaConfigEntry
from .entity import OspaEntity, OspaEntityDescription
from .ospa import DATAPOINTS

PARALLEL_UPDATES = 0

# Installations rarely have more than one salt electrolysis unit.
RARE = ("electrolysis_2_", "electrolysis_3_", "electrolysis_4_")


@dataclass(frozen=True, kw_only=True)
class OspaBinarySensorEntityDescription(OspaEntityDescription, BinarySensorEntityDescription):
    """A binary sensor for one boolean datapoint."""


STATES: tuple[OspaBinarySensorEntityDescription, ...] = (
    OspaBinarySensorEntityDescription(
        key="filter_pump_running", device_class=BinarySensorDeviceClass.RUNNING
    ),
    OspaBinarySensorEntityDescription(key="heating", device_class=BinarySensorDeviceClass.HEAT),
    OspaBinarySensorEntityDescription(
        key="fresh_water_valve", device_class=BinarySensorDeviceClass.OPENING
    ),
    OspaBinarySensorEntityDescription(
        key="gutter_cleaning",
        device_class=BinarySensorDeviceClass.RUNNING,
        exists_with="has_surge_tank",
    ),
    OspaBinarySensorEntityDescription(key="half_load"),
    OspaBinarySensorEntityDescription(
        key="water_values_valid", entity_category=EntityCategory.DIAGNOSTIC
    ),
    OspaBinarySensorEntityDescription(
        key="any_fault", device_class=BinarySensorDeviceClass.PROBLEM
    ),
    OspaBinarySensorEntityDescription(
        key="any_warning", device_class=BinarySensorDeviceClass.PROBLEM
    ),
)

# Every single fault and warning of the catalog. The collective ones above are the main
# entities; the single ones say which, on the device page under diagnostics.
PROBLEMS: tuple[OspaBinarySensorEntityDescription, ...] = tuple(
    OspaBinarySensorEntityDescription(
        key=datapoint.key,
        device_class=BinarySensorDeviceClass.PROBLEM,
        entity_category=EntityCategory.DIAGNOSTIC,
        entity_registry_enabled_default=not datapoint.key.startswith(RARE),
    )
    for datapoint in DATAPOINTS
    if datapoint.group in ("fault", "warning") and datapoint.key not in ("any_fault", "any_warning")
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: OspaConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the binary sensors of a controller."""
    coordinator = entry.runtime_data
    async_add_entities(
        OspaBinarySensor(coordinator, description)
        for description in STATES + PROBLEMS
        if OspaEntity.exists(coordinator, description)
    )


class OspaBinarySensor(OspaEntity, BinarySensorEntity):
    """A boolean datapoint."""

    entity_description: OspaBinarySensorEntityDescription

    @property
    def is_on(self) -> bool | None:
        """True if the controller reports true."""
        value = self.value
        return None if value is None else bool(value)
