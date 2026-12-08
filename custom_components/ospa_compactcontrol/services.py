"""Actions of the integration."""

import voluptuous as vol
from homeassistant.components.light import DOMAIN as LIGHT_DOMAIN
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import service

from .const import DOMAIN
from .light import SCENES

SAVE_LIGHT_SCENE = "save_light_scene"

BYTE = vol.All(vol.Coerce(int), vol.Range(min=0, max=255))


@callback
def async_setup_services(hass: HomeAssistant) -> None:
    """Register the actions. They only reach entities that exist, i.e. with controls allowed."""
    service.async_register_platform_entity_service(
        hass,
        DOMAIN,
        SAVE_LIGHT_SCENE,
        entity_domain=LIGHT_DOMAIN,
        schema={
            vol.Required("scene"): vol.In(SCENES),
            vol.Required("rgb_color"): vol.All(
                vol.ExactSequence((BYTE, BYTE, BYTE)), vol.Coerce(tuple)
            ),
            vol.Optional("white", default=0): BYTE,
            vol.Optional("color_change", default=False): cv.boolean,
            vol.Optional("speed", default=0): BYTE,
        },
        func="async_save_scene",
    )
