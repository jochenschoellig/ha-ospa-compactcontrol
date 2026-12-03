"""The config flow against the simulator."""

import pytest
from homeassistant.config_entries import SOURCE_DHCP, SOURCE_USER
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers.service_info.dhcp import DhcpServiceInfo
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.ospa_compactcontrol import config_flow
from custom_components.ospa_compactcontrol.const import DOMAIN

from .conftest import _free_port

pytestmark = pytest.mark.usefixtures("enable_custom_integrations", "socket_enabled")

MAC = "02:00:00:00:00:01"  # a locally administered example address


@pytest.fixture(autouse=True)
def no_setup(monkeypatch) -> None:
    """Test the flow only: do not set up the entry it creates."""

    async def setup(*_args) -> bool:
        return True

    monkeypatch.setattr("custom_components.ospa_compactcontrol.async_setup_entry", setup)


def use_port(monkeypatch, port: int) -> None:
    monkeypatch.setattr(config_flow, "DEFAULT_PORT", port)


async def test_user(hass: HomeAssistant, simulator, monkeypatch) -> None:
    sim = simulator()
    use_port(monkeypatch, sim.port)
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert result["type"] is FlowResultType.FORM
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"host": sim.host, "password": ""}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Schwimmbad"
    assert result["data"] == {"host": sim.host, "password": "", "port": sim.port}
    assert result["result"].unique_id is None


async def test_user_errors_then_success(hass: HomeAssistant, simulator, monkeypatch) -> None:
    use_port(monkeypatch, _free_port())
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"host": "127.0.0.1", "password": ""}
    )
    assert result["errors"] == {"base": "cannot_connect"}

    sim = simulator(password="secret")
    use_port(monkeypatch, sim.port)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"host": sim.host, "password": "wrong"}
    )
    assert result["errors"] == {"base": "invalid_auth"}
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"host": sim.host, "password": "secret"}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"]["password"] == "secret"


async def test_user_already_configured(hass: HomeAssistant) -> None:
    MockConfigEntry(domain=DOMAIN, data={"host": "192.0.2.10", "password": ""}).add_to_hass(hass)
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"host": "192.0.2.10", "password": ""}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


def dhcp(ip: str) -> DhcpServiceInfo:
    return DhcpServiceInfo(ip=ip, hostname="ospamessstation-ccs", macaddress=MAC.replace(":", ""))


async def test_dhcp(hass: HomeAssistant, simulator, monkeypatch) -> None:
    sim = simulator()
    use_port(monkeypatch, sim.port)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_DHCP}, data=dhcp(sim.host)
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "discovery_confirm"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"password": ""})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["result"].unique_id == MAC


async def test_dhcp_updates_the_address(hass: HomeAssistant) -> None:
    entry = MockConfigEntry(domain=DOMAIN, unique_id=MAC, data={"host": "192.0.2.10"})
    entry.add_to_hass(hass)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_DHCP}, data=dhcp("192.0.2.11")
    )
    assert result["reason"] == "already_configured"
    assert entry.data["host"] == "192.0.2.11"


async def test_dhcp_gives_a_manual_entry_its_unique_id(hass: HomeAssistant) -> None:
    entry = MockConfigEntry(domain=DOMAIN, data={"host": "192.0.2.10"})
    entry.add_to_hass(hass)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_DHCP}, data=dhcp("192.0.2.10")
    )
    assert result["reason"] == "already_configured"
    assert entry.unique_id == MAC


async def test_reauth(hass: HomeAssistant, simulator, mock_entry_data) -> None:
    sim = simulator(password="new")
    entry = MockConfigEntry(domain=DOMAIN, data=mock_entry_data(sim, "old"))
    entry.add_to_hass(hass)
    result = await entry.start_reauth_flow(hass)
    assert result["step_id"] == "reauth_confirm"
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"password": "old"})
    assert result["errors"] == {"base": "invalid_auth"}
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"password": "new"})
    assert result["reason"] == "reauth_successful"
    assert entry.data["password"] == "new"


async def test_reconfigure(hass: HomeAssistant, simulator, mock_entry_data) -> None:
    sim = simulator()
    entry = MockConfigEntry(domain=DOMAIN, data={**mock_entry_data(sim), "host": "192.0.2.10"})
    entry.add_to_hass(hass)
    result = await entry.start_reconfigure_flow(hass)
    assert result["step_id"] == "reconfigure"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"host": sim.host, "password": ""}
    )
    assert result["reason"] == "reconfigure_successful"
    assert entry.data["host"] == sim.host
