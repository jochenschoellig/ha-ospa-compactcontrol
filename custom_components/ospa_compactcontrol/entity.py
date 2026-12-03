"""Base class of all entities: one datapoint of the controller each."""

from dataclasses import dataclass
from typing import Any

from homeassistant.helpers.entity import Entity, EntityDescription

from .coordinator import OspaCoordinator
from .ospa import BY_KEY

WATER_VALUES_VALID = BY_KEY["water_values_valid"].name


@dataclass(frozen=True, kw_only=True)
class OspaEntityDescription(EntityDescription):
    """`key` is the datapoint's English key from the API catalog; it is also the translation key.

    water_value: only available while the probes measure (`water_values_valid`).
    available_with: the key of a boolean datapoint that must be true, e.g. `redox_control`.
    exists_with: the key of a boolean datapoint that must be true for the entity to be created.
    """

    water_value: bool = False
    available_with: str | None = None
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
        if description.available_with:
            watched.add(BY_KEY[description.available_with].name)
        self._watched = frozenset(watched)

    @staticmethod
    def exists(coordinator: OspaCoordinator, description: OspaEntityDescription) -> bool:
        """True if the installation has what the entity shows."""
        return (
            description.exists_with is None
            or coordinator.client.get(description.exists_with) is True
        )

    @property
    def value(self) -> Any:
        """The datapoint's current value."""
        return self.coordinator.client.state.get(self._datapoint)

    @property
    def available(self) -> bool:
        """Unavailable while disconnected, and water values while the probes do not measure."""
        client = self.coordinator.client
        description = self.entity_description
        return (
            client.connected
            and self.value is not None
            and (not description.water_value or client.state.get(WATER_VALUES_VALID) is True)
            and (
                description.available_with is None or client.get(description.available_with) is True
            )
        )

    async def async_added_to_hass(self) -> None:
        """Subscribe to the datapoints this entity shows."""
        self.async_on_remove(
            self.coordinator.async_add_listener(self._watched, self.async_write_ha_state)
        )
