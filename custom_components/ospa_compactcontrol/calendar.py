"""The filter timer program as a calendar: one event for each run of the filter pump.

Read only: the program is set on the controller's display. The controller does not push a
changed program; it arrives with the hourly refresh (see the API repository, docs/behavior.md).
"""

from dataclasses import dataclass
from datetime import datetime

from homeassistant.components.calendar import (
    CalendarEntity,
    CalendarEntityDescription,
    CalendarEvent,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.translation import async_get_translations
from homeassistant.util import dt as dt_util

from .const import DOMAIN
from .coordinator import OspaConfigEntry
from .entity import OspaEntity, OspaEntityDescription
from .ospa import schedule

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class OspaCalendarEntityDescription(OspaEntityDescription, CalendarEntityDescription):
    """A calendar for one datapoint."""


FILTER_SCHEDULE = OspaCalendarEntityDescription(key="filter_schedule")
# The event's title: the filter pump's entity name in the user's language.
PUMP_NAME_KEY = f"component.{DOMAIN}.entity.binary_sensor.filter_pump_running.name"


async def async_setup_entry(
    hass: HomeAssistant,
    entry: OspaConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the filter timer program."""
    async_add_entities([OspaFilterSchedule(entry.runtime_data, FILTER_SCHEDULE)])


class OspaFilterSchedule(OspaEntity, CalendarEntity):
    """The runs of the timer program, as set on the controller, whatever the filter mode."""

    entity_description: OspaCalendarEntityDescription

    _summary = "Filter pump"

    @property
    def available(self) -> bool:
        """Unavailable while disconnected or without a readable program."""
        return super().available and self._program is not None

    @property
    def _program(self) -> list[schedule.Window] | None:
        return schedule.windows(self.value)

    @property
    def event(self) -> CalendarEvent | None:
        """The run now, or else the next one."""
        if not self._program:
            return None
        now = dt_util.now()
        run = next(self._runs(now, now + schedule.LOOKAHEAD), None)
        return None if run is None else self._event(run)

    async def async_get_events(
        self, hass: HomeAssistant, start_date: datetime, end_date: datetime
    ) -> list[CalendarEvent]:
        """The runs between `start_date` and `end_date`."""
        if not self._program:
            return []
        return [self._event(run) for run in self._runs(start_date, end_date)]

    async def async_added_to_hass(self) -> None:
        """Take the event title from the translations, then follow the program."""
        translations = await async_get_translations(
            self.hass, self.hass.config.language, "entity", [DOMAIN]
        )
        self._summary = translations.get(PUMP_NAME_KEY, self._summary)
        await super().async_added_to_hass()

    def _runs(self, start: datetime, end: datetime):
        program = self._program or []
        return schedule.runs(program, start, end, dt_util.get_default_time_zone())

    def _event(self, run: schedule.Run) -> CalendarEvent:
        return CalendarEvent(start=run.start, end=run.end, summary=self._summary)
