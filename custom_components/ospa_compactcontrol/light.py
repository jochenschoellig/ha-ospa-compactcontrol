"""The underwater light, its scenes as effects. Only with the option that allows controls."""

from dataclasses import dataclass
from typing import Any

from homeassistant.components.light import (
    ATTR_EFFECT,
    ColorMode,
    LightEntity,
    LightEntityDescription,
    LightEntityFeature,
)
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import DOMAIN
from .coordinator import OspaConfigEntry, OspaCoordinator
from .entity import (
    OspaEntity,
    OspaEntityDescription,
    async_controls_allowed,
    async_remove_missing,
)
from .ospa import BY_KEY, save_light_scene, select_light_scene, set_light

PARALLEL_UPDATES = 1

HAS_DMX = "has_dmx_light"
SCENE = BY_KEY["light_scene"].name
# The web app offers six scenes (API repository, docs/datapoints.md, "Light scenes").
SCENES = [f"scene_{number}" for number in range(1, 7)]


@dataclass(frozen=True, kw_only=True)
class OspaLightEntityDescription(OspaEntityDescription, LightEntityDescription):
    """The light."""


LIGHT = OspaLightEntityDescription(key="light", exists_with="has_light")


async def async_setup_entry(
    hass: HomeAssistant,
    entry: OspaConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Add the light if the installation has one and controls are allowed."""
    coordinator = entry.runtime_data
    if not async_controls_allowed(hass, coordinator, Platform.LIGHT):
        return
    async_remove_missing(hass, coordinator, Platform.LIGHT, [LIGHT])
    if OspaEntity.exists(coordinator, LIGHT):
        async_add_entities([OspaLight(coordinator, LIGHT)])


class OspaLight(OspaEntity, LightEntity):
    """On and off; with DMX, the scenes are its effects.

    The controller switches the light and selects the scene independently: selecting a scene
    does not switch the light on, so turning on with an effect sends both.
    """

    entity_description: OspaLightEntityDescription
    _attr_color_mode = ColorMode.ONOFF
    _attr_supported_color_modes = frozenset({ColorMode.ONOFF})

    def __init__(self, coordinator: OspaCoordinator, description: OspaLightEntityDescription):
        """Set up the light; the scenes only with DMX."""
        super().__init__(coordinator, description)
        self._has_scenes = coordinator.has(HAS_DMX)
        if self._has_scenes:
            self._attr_supported_features = LightEntityFeature.EFFECT
            self._attr_effect_list = SCENES
            self._watched = self._watched | {SCENE}

    @property
    def is_on(self) -> bool | None:
        """True if the controller reports the light on."""
        value = self.value
        return None if value is None else bool(value)

    @property
    def effect(self) -> str | None:
        """The selected scene."""
        scene = self.coordinator.client.state.get(SCENE)
        if not self._has_scenes or not isinstance(scene, int) or not 0 <= scene < len(SCENES):
            return None
        return SCENES[scene]

    async def async_turn_on(self, **kwargs: Any) -> None:
        """Select the scene, if one is given, then switch the light on."""
        effect = kwargs.get(ATTR_EFFECT)
        if effect is not None and self._has_scenes and effect != self.effect:
            await self.coordinator.async_write(select_light_scene(SCENES.index(effect)))
        if not self.is_on:
            await self.coordinator.async_write(set_light(True))

    async def async_turn_off(self, **kwargs: Any) -> None:
        """Switch the light off."""
        await self.coordinator.async_write(set_light(False))

    async def async_save_scene(
        self,
        scene: str,
        rgb_color: tuple[int, int, int],
        white: int = 0,
        color_change: bool = False,
        speed: int = 0,
    ) -> None:
        """Store new colors in a scene (action save_light_scene). Does not switch the light on."""
        if not self._has_scenes:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="no_scenes")
        red, green, blue = rgb_color
        await self.coordinator.async_write(
            save_light_scene(
                SCENES.index(scene), red, green, blue, white, speed=speed, color_change=color_change
            )
        )
