"""Set up a controller: by its address, or found through DHCP."""

import logging
from collections.abc import Mapping
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.const import CONF_HOST, CONF_PASSWORD, CONF_PORT
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.device_registry import format_mac
from homeassistant.helpers.selector import (
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)
from homeassistant.helpers.service_info.dhcp import DhcpServiceInfo

from .const import CONF_CONTROLS, DEFAULT_NAME, DEFAULT_PORT, DOMAIN
from .ospa import OspaAuthError, OspaClient, OspaConnectionError

_LOGGER = logging.getLogger(__name__)

PASSWORD_SELECTOR = TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))


class OspaConfigFlow(ConfigFlow, domain=DOMAIN):
    """Config flow for the Ospa-CompactControl Web S."""

    VERSION = 1

    def __init__(self) -> None:
        """Set up the flow."""
        self._host: str | None = None

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OspaOptionsFlow:
        """Options: whether the integration may switch equipment."""
        return OspaOptionsFlow()

    async def _async_try_login(
        self, host: str, password: str, port: int
    ) -> tuple[str | None, dict[str, str]]:
        """Log in once, read the state and close. Returns the installation name and errors."""
        client = OspaClient(host, password, port=port, session=async_get_clientsession(self.hass))
        try:
            await client.connect()
        except OspaAuthError:
            return None, {"base": "invalid_auth"}
        except OspaConnectionError:
            return None, {"base": "cannot_connect"}
        except Exception:
            _LOGGER.exception("Unexpected error connecting to %s", host)
            return None, {"base": "unknown"}
        name = client.get("installation_name")
        await client.close()
        return name or DEFAULT_NAME, {}

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Enter the controller's address and password."""
        errors: dict[str, str] = {}
        if user_input is not None:
            host = user_input[CONF_HOST].strip()
            password = user_input.get(CONF_PASSWORD, "")
            self._async_abort_entries_match({CONF_HOST: host})
            title, errors = await self._async_try_login(host, password, DEFAULT_PORT)
            if title is not None:
                return self.async_create_entry(
                    title=title,
                    data={CONF_HOST: host, CONF_PASSWORD: password, CONF_PORT: DEFAULT_PORT},
                )
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(
                vol.Schema(
                    {
                        vol.Required(CONF_HOST): str,
                        vol.Optional(CONF_PASSWORD, default=""): PASSWORD_SELECTOR,
                    }
                ),
                user_input,
            ),
            errors=errors,
        )

    async def async_step_dhcp(self, discovery_info: DhcpServiceInfo) -> ConfigFlowResult:
        """A controller announced itself through DHCP: its MAC address is the unique id."""
        mac = format_mac(discovery_info.macaddress)
        await self.async_set_unique_id(mac)
        self._abort_if_unique_id_configured(updates={CONF_HOST: discovery_info.ip})
        # An entry added by address has no unique id yet: give it this one.
        for entry in self._async_current_entries(include_ignore=False):
            if entry.unique_id is None and entry.data.get(CONF_HOST) == discovery_info.ip:
                self.hass.config_entries.async_update_entry(entry, unique_id=mac)
                return self.async_abort(reason="already_configured")
        self._host = discovery_info.ip
        self.context["title_placeholders"] = {"host": discovery_info.ip}
        return await self.async_step_discovery_confirm()

    async def async_step_discovery_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Confirm a discovered controller, with its password if it has one."""
        if self._host is None:
            return self.async_abort(reason="unknown")
        errors: dict[str, str] = {}
        if user_input is not None:
            password = user_input.get(CONF_PASSWORD, "")
            title, errors = await self._async_try_login(self._host, password, DEFAULT_PORT)
            if title is not None:
                return self.async_create_entry(
                    title=title,
                    data={CONF_HOST: self._host, CONF_PASSWORD: password, CONF_PORT: DEFAULT_PORT},
                )
        return self.async_show_form(
            step_id="discovery_confirm",
            data_schema=vol.Schema({vol.Optional(CONF_PASSWORD, default=""): PASSWORD_SELECTOR}),
            description_placeholders={"host": self._host},
            errors=errors,
        )

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        """The controller refused the password."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Enter the new password."""
        entry = self._get_reauth_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            password = user_input.get(CONF_PASSWORD, "")
            title, errors = await self._async_try_login(
                entry.data[CONF_HOST], password, entry.data.get(CONF_PORT, DEFAULT_PORT)
            )
            if title is not None:
                return self.async_update_reload_and_abort(
                    entry, data_updates={CONF_PASSWORD: password}
                )
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema({vol.Optional(CONF_PASSWORD, default=""): PASSWORD_SELECTOR}),
            description_placeholders={"host": entry.data[CONF_HOST]},
            errors=errors,
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Change the address or the password."""
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            host = user_input[CONF_HOST].strip()
            password = user_input.get(CONF_PASSWORD, "")
            if host != entry.data[CONF_HOST]:
                self._async_abort_entries_match({CONF_HOST: host})
            title, errors = await self._async_try_login(
                host, password, entry.data.get(CONF_PORT, DEFAULT_PORT)
            )
            if title is not None:
                return self.async_update_reload_and_abort(
                    entry, data_updates={CONF_HOST: host, CONF_PASSWORD: password}
                )
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=self.add_suggested_values_to_schema(
                vol.Schema(
                    {
                        vol.Required(CONF_HOST): str,
                        vol.Optional(CONF_PASSWORD, default=""): PASSWORD_SELECTOR,
                    }
                ),
                user_input or {CONF_HOST: entry.data[CONF_HOST]},
            ),
            errors=errors,
        )


class OspaOptionsFlow(OptionsFlowWithReload):
    """Allow or forbid controls. The entry reloads, so the control entities appear or go."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Show the option."""
        if user_input is not None:
            return self.async_create_entry(data=user_input)
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_CONTROLS,
                        default=self.config_entry.options.get(CONF_CONTROLS, False),
                    ): bool
                }
            ),
            description_placeholders={"host": self.config_entry.data[CONF_HOST]},
        )
