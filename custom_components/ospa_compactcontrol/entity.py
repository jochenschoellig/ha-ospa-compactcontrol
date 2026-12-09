"""Base class of all entities: one datapoint of the controller each."""

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity import Entity, EntityDescription

from .const import DOMAIN
from .coordinator import OspaCoordinator
from .ospa import BY_KEY

WATER_VALUES_VALID = BY_KEY["water_values_valid"].name


@dataclass(frozen=True, kw_only=True)
class OspaEntityDescription(EntityDescription):
    """`key` is the datapoint's English key from the API catalog; it is also the translation key.

    water_value: only available while the probes measure (`water_values_valid`).
    exists_with: the key of a boolean datapoint that must be true for the entity to be created,
    e.g. `has_light` or `redox_control`. The entry reloads when it changes.
    """

    water_value: bool = False
    exists_with: str | None = None


class OspaEntity(Entity):
    """An entity showing one datapoint."""

    _attr_has_entity_name = True
    _attr_should_poll = False
    entity_description: OspaEntityDescription

    def __init__(self, coordinator: OspaCoordinator, description: OspaEntityDescription) -> None:
        """Set up the entity for one datapoint."""
        self.coordinator = coordinator
        self.entity_description = description
        self._datapoint = BY_KEY[description.key].name
        self._attr_translation_key = description.translation_key or description.key
        self._attr_unique_id = f"{coordinator.entry.entry_id}_{description.key}"
        self._attr_device_info = coordinator.device_info
        watched = {self._datapoint}
        if description.water_value:
            watched.add(WATER_VALUES_VALID)
        self._watched = frozenset(watched)

    @staticmethod
    def exists(coordinator: OspaCoordinator, description: OspaEntityDescription) -> bool:
        """True if the installation has what the entity shows."""
        return description.exists_with is None or coordinator.has(description.exists_with)

    @property
    def value(self) -> Any:
        """The datapoint's current value."""
        return self.coordinator.client.state.get(self._datapoint)

    @property
    def available(self) -> bool:
        """Unavailable while disconnected, and water values while the probes do not measure."""
        client = self.coordinator.client
        water_value = self.entity_description.water_value
        return (
            client.connected
            and self.value is not None
            and (not water_value or client.state.get(WATER_VALUES_VALID) is True)
        )

    async def async_added_to_hass(self) -> None:
        """Subscribe to the datapoints this entity shows."""
        self.async_on_remove(
            self.coordinator.async_add_listener(self._watched, self.async_write_ha_state)
        )


@callback
def async_controls_allowed(hass: HomeAssistant, coordinator: OspaCoordinator, domain: str) -> bool:
    """True if the entry may have control entities on platform `domain`.

    Otherwise remove the ones left from a time when controls were allowed, so they do not stay
    behind as unavailable entities.
    """
    if coordinator.controls_enabled:
        return True
    registry = er.async_get(hass)
    for entry in er.async_entries_for_config_entry(registry, coordinator.entry.entry_id):
        if entry.domain == domain:
            registry.async_remove(entry.entity_id)
    return False


@callback
def async_remove_missing(
    hass: HomeAssistant,
    coordinator: OspaCoordinator,
    domain: str,
    descriptions: Iterable[OspaEntityDescription],
) -> None:
    """Remove the entities of `descriptions` the installation no longer has.

    So an entity of equipment that was removed, or of redox control that was switched off, does
    not stay behind as an entity the integration no longer provides.
    """
    registry = er.async_get(hass)
    for description in descriptions:
        if not OspaEntity.exists(coordinator, description):
            unique_id = f"{coordinator.entry.entry_id}_{description.key}"
            if entity_id := registry.async_get_entity_id(domain, DOMAIN, unique_id):
                registry.async_remove(entity_id)
