"""The filter mode and the temporary filter pump switch. Only with controls allowed."""

from dataclasses import dataclass

from homeassistant.components.select import SelectEntity, SelectEntityDescription
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import OspaConfigEntry, OspaCoordinator
from .entity import OspaEntity, OspaEntityDescription, async_controls_allowed
from .ospa import BY_KEY, FilterMode, FilterOverride, set_filter_mode, set_filter_override

PARALLEL_UPDATES = 1

FILTER_MODE = BY_KEY["filter_mode"].name
# The controller allows the override only while it follows the timer program.
TIMER_PROGRAM = 2

# As the filter mode sensor (sensor.py), so both show the same states.
MODE_OPTIONS = {
    FilterMode.ON: "on",
    FilterMode.OFF: "off",
    FilterMode.PROGRAM: "program",
}

OPTIONS = {
    FilterOverride.PROGRAM: "program",
    FilterOverride.ON: "on",
    FilterOverride.OFF: "off",
}


@dataclass(frozen=True, kw_only=True)
class OspaSelectEntityDescription(OspaEntityDescription, SelectEntityDescription):
    """A select for one datapoint."""


FILTER_MODE_SELECT = OspaSelectEntityDescription(
    key="filter_mode", options=list(MODE_OPTIONS.values())
)

FILTER_PUMP_OVERRIDE = OspaSelectEntityDescription(
    key="filter_pump_override", options=list(OPTIONS.values())
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: OspaConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the filter mode and the filter pump override if controls are allowed."""
    coordinator = entry.runtime_data
    if async_controls_allowed(hass, coordinator, Platform.SELECT):
        async_add_entities(
            [
                OspaFilterMode(coordinator, FILTER_MODE_SELECT),
                OspaFilterPumpOverride(coordinator, FILTER_PUMP_OVERRIDE),
            ]
        )


class OspaFilterMode(OspaEntity, SelectEntity):
    """On, off or timer program, as on the controller's display.

    Off stops filtering, and the heating only runs while the pump runs.
    """

    entity_description: OspaSelectEntityDescription

    @property
    def current_option(self) -> str | None:
        """The mode the controller reports."""
        try:
            return MODE_OPTIONS[FilterMode(self.value)]
        except TypeError, ValueError:
            return None

    async def async_select_option(self, option: str) -> None:
        """Send the mode and wait until the controller confirms it."""
        mode = next(key for key, value in MODE_OPTIONS.items() if value == option)
        await self.coordinator.async_write(set_filter_mode(mode))


class OspaFilterPumpOverride(OspaEntity, SelectEntity):
    """Timer program, temporarily on or temporarily off, until the next program start."""

    entity_description: OspaSelectEntityDescription

    def __init__(self, coordinator: OspaCoordinator, description: OspaSelectEntityDescription):
        """Also follow the filter mode, which decides whether the override is allowed."""
        super().__init__(coordinator, description)
        self._watched = self._watched | {FILTER_MODE}

    @property
    def available(self) -> bool:
        """Only while the controller follows its timer program."""
        return super().available and self.coordinator.client.state.get(FILTER_MODE) == TIMER_PROGRAM

    @property
    def current_option(self) -> str | None:
        """The override the controller reports."""
        try:
            return OPTIONS[FilterOverride(self.value)]
        except TypeError, ValueError:
            return None

    async def async_select_option(self, option: str) -> None:
        """Send the override and wait until the controller confirms it."""
        override = next(key for key, value in OPTIONS.items() if value == option)
        await self.coordinator.async_write(set_filter_override(override))
