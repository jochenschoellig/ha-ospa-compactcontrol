"""The target water temperature. Only with the option that allows controls."""

from dataclasses import dataclass

from homeassistant.components.number import (
    NumberDeviceClass,
    NumberEntity,
    NumberEntityDescription,
    NumberMode,
)
from homeassistant.const import Platform, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import OspaConfigEntry
from .entity import OspaEntity, OspaEntityDescription, async_controls_allowed
from .ospa import set_target_temperature
from .ospa.commands import (
    TARGET_TEMPERATURE_MAX,
    TARGET_TEMPERATURE_MIN,
    TARGET_TEMPERATURE_STEP,
)

# One command at a time: the controller confirms each one.
PARALLEL_UPDATES = 1


@dataclass(frozen=True, kw_only=True)
class OspaNumberEntityDescription(OspaEntityDescription, NumberEntityDescription):
    """A number for one datapoint."""


TARGET_TEMPERATURE = OspaNumberEntityDescription(
    key="target_temperature",
    device_class=NumberDeviceClass.TEMPERATURE,
    native_unit_of_measurement=UnitOfTemperature.CELSIUS,
    native_min_value=TARGET_TEMPERATURE_MIN,
    native_max_value=TARGET_TEMPERATURE_MAX,
    native_step=TARGET_TEMPERATURE_STEP,
    mode=NumberMode.BOX,
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: OspaConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the target temperature if controls are allowed."""
    coordinator = entry.runtime_data
    if async_controls_allowed(hass, coordinator, Platform.NUMBER):
        async_add_entities([OspaTargetTemperature(coordinator, TARGET_TEMPERATURE)])


class OspaTargetTemperature(OspaEntity, NumberEntity):
    """The target water temperature, 3 to 38 °C in steps of 0.2 °C."""

    entity_description: OspaNumberEntityDescription

    @property
    def native_value(self) -> float | None:
        """The target the controller reports."""
        return self.value

    async def async_set_native_value(self, value: float) -> None:
        """Send the new target and wait until the controller confirms it."""
        await self.coordinator.async_write(set_target_temperature(value))
