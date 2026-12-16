"""Operating states, faults and warnings."""

from dataclasses import dataclass

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.const import EntityCategory, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import BACKWASH, SETTLING, OspaConfigEntry, OspaCoordinator
from .entity import OspaEntity, OspaEntityDescription, async_remove_missing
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
    # Not the HEAT device class: that one means "hot"/"normal", this is whether the heating runs.
    OspaBinarySensorEntityDescription(key="heating"),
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
    async_remove_missing(hass, coordinator, Platform.BINARY_SENSOR, STATES + PROBLEMS)
    entities: list[BinarySensorEntity] = [
        OspaBinarySensor(coordinator, description)
        for description in STATES + PROBLEMS
        if OspaEntity.exists(coordinator, description)
    ]
    entities.append(OspaSettlingBinarySensor(coordinator))
    entities.append(OspaBackwashBinarySensor(coordinator))
    async_add_entities(entities)


class OspaBinarySensor(OspaEntity, BinarySensorEntity):
    """A boolean datapoint."""

    entity_description: OspaBinarySensorEntityDescription

    @property
    def is_on(self) -> bool | None:
        """True if the controller reports true."""
        value = self.value
        return None if value is None else bool(value)


class OspaSettlingBinarySensor(BinarySensorEntity):
    """On while the water values still settle after a pump start.

    Derived by the integration (see `ospa/settling.py`), not a datapoint: the water value
    sensors keep showing the values meanwhile, so the history shows how the system behaves.
    """

    _attr_has_entity_name = True
    _attr_should_poll = False
    _attr_translation_key = SETTLING

    def __init__(self, coordinator: OspaCoordinator) -> None:
        """Set up the entity."""
        self.coordinator = coordinator
        self._attr_unique_id = f"{coordinator.entry.entry_id}_{SETTLING}"
        self._attr_device_info = coordinator.device_info

    @property
    def available(self) -> bool:
        """Unavailable while disconnected."""
        return self.coordinator.client.connected

    @property
    def is_on(self) -> bool:
        """True while the values settle."""
        return self.coordinator.water_values_settling

    async def async_added_to_hass(self) -> None:
        """Follow the coordinator's settling state."""
        self.async_on_remove(
            self.coordinator.async_add_listener(frozenset({SETTLING}), self.async_write_ha_state)
        )


class OspaBackwashBinarySensor(BinarySensorEntity):
    """On while the filter backwash runs.

    Derived by the integration (see `ospa/backwash.py`), not a datapoint: the controller reports
    no backwash and keeps its schedule to itself. The water value sensors are unavailable
    meanwhile, because the values are invalid.
    """

    _attr_has_entity_name = True
    _attr_should_poll = False
    _attr_device_class = BinarySensorDeviceClass.RUNNING
    _attr_translation_key = BACKWASH

    def __init__(self, coordinator: OspaCoordinator) -> None:
        """Set up the entity."""
        self.coordinator = coordinator
        self._attr_unique_id = f"{coordinator.entry.entry_id}_{BACKWASH}"
        self._attr_device_info = coordinator.device_info

    @property
    def available(self) -> bool:
        """Unavailable while disconnected."""
        return self.coordinator.client.connected

    @property
    def is_on(self) -> bool:
        """True while the backwash runs."""
        return self.coordinator.backwash.running

    async def async_added_to_hass(self) -> None:
        """Follow the coordinator's backwash state."""
        self.async_on_remove(
            self.coordinator.async_add_listener(frozenset({BACKWASH}), self.async_write_ha_state)
        )
