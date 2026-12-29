"""The client against the simulated controller. No Home Assistant involved."""

import asyncio
from collections.abc import AsyncIterator, Callable

import aiohttp
import pytest

from custom_components.ospa_compactcontrol.ospa import (
    DATAPOINTS,
    Command,
    FilterOverride,
    OspaAuthError,
    OspaClient,
    OspaCommandTimeoutError,
    OspaConnectionError,
    OspaNotConnectedError,
    set_filter_override,
    set_light,
    set_target_temperature,
)

from .conftest import Simulator, _free_port

pytestmark = pytest.mark.usefixtures("socket_enabled")


@pytest.fixture
async def session() -> AsyncIterator[aiohttp.ClientSession]:
    async with aiohttp.ClientSession() as session:
        yield session


async def wait_for(condition: Callable[[], bool], timeout: float = 5.0) -> None:
    async with asyncio.timeout(timeout):
        while not condition():
            await asyncio.sleep(0.02)


def client_for(sim: Simulator, session: aiohttp.ClientSession, **kwargs) -> OspaClient:
    return OspaClient(sim.host, port=sim.port, session=session, **kwargs)


async def test_connect_reads_full_state(simulator, session) -> None:
    client = client_for(simulator(), session)
    await client.connect()
    try:
        assert client.connected
        assert set(client.state) == {dp.name for dp in DATAPOINTS}
        assert client.get("water_values_valid") is False
        assert client.get("filter_mode") == 2
    finally:
        await client.close()
    assert not client.connected


async def test_password(simulator, session) -> None:
    sim = simulator(password="secret")
    client = OspaClient(sim.host, "secret", port=sim.port, session=session)
    await client.connect()
    await client.close()


async def test_wrong_password(simulator, session) -> None:
    sim = simulator(password="secret")
    client = OspaClient(sim.host, "wrong", port=sim.port, session=session)
    with pytest.raises(OspaAuthError):
        await client.connect()
    assert client.auth_failed
    assert not client.connected


async def test_no_controller(session) -> None:
    client = OspaClient("127.0.0.1", port=_free_port(), session=session)
    with pytest.raises(OspaConnectionError):
        await client.connect()


async def test_write_target_temperature(simulator, session) -> None:
    client = client_for(simulator(), session)
    await client.connect()
    try:
        assert await client.write(set_target_temperature(28.25)) == 28.2
        assert client.get("target_temperature") == 28.2
    finally:
        await client.close()


async def test_write_light(simulator, session) -> None:
    client = client_for(simulator(), session)
    await client.connect()
    try:
        assert await client.write(set_light(True)) is True
        assert client.get("light") is True
    finally:
        await client.close()


async def test_write_not_confirmed(simulator, session) -> None:
    client = client_for(simulator(ignore_writes=True), session)
    await client.connect()
    try:
        with pytest.raises(OspaCommandTimeoutError):
            await client.write(set_target_temperature(30), timeout=0.5)
    finally:
        await client.close()


async def test_write_when_not_connected(session) -> None:
    client = OspaClient("192.0.2.10", session=session)
    with pytest.raises(OspaNotConnectedError):
        await client.write(set_light(True))


async def test_write_refuses_commands_outside_the_list(simulator, session) -> None:
    sim = simulator()
    client = client_for(sim, session)
    await client.connect()
    try:
        cover = Command("AppAbdeckung", [1, 2, 0, 0, 1, 0, 23547861], "AppAbdeckung", None)
        with pytest.raises(ValueError, match="not in the list"):
            await client.write(cover)
    finally:
        await client.close()
    assert "AppAbdeckung" not in sim.output()


async def test_filter_pump_start(simulator, session) -> None:
    client = client_for(simulator(), session)
    changes: list[dict] = []
    client.add_state_listener(changes.append)
    await client.connect()
    try:
        assert await client.write(set_filter_override(FilterOverride.ON)) == 1
        await wait_for(lambda: client.get("water_values_valid") is True)
        assert client.get("filter_pump_running") is True
        assert {"FilteranlageBetrieb": True, "SbEin": True} in changes
    finally:
        await client.close()


async def test_heartbeat(simulator, session) -> None:
    sim = simulator()
    client = client_for(sim, session, heartbeat_interval=0.1)
    await client.connect()
    await asyncio.sleep(0.35)
    await client.close()
    assert sim.output().count('{"code":200,"msg":"heartbeat"}') >= 2


async def test_reconnect_after_connection_loss(simulator, session) -> None:
    sim = simulator()
    client = client_for(sim, session, reconnect_delays=(0.2,))
    events: list[bool] = []
    client.add_connection_listener(events.append)
    await client.connect()
    try:
        sim.restart()
        await wait_for(lambda: events == [True, False, True])
        assert client.connected
        assert await client.write(set_target_temperature(27)) == 27.0
    finally:
        await client.close()
    assert events == [True, False, True, False]


async def test_password_refused_on_reconnect(simulator, session) -> None:
    """The listeners hear of a refused password also when the connection was lost before."""
    sim = simulator()
    client = client_for(sim, session, reconnect_delays=(0.2,))
    events: list[bool] = []
    client.add_connection_listener(events.append)
    await client.connect()
    try:
        sim.args += ["--password", "secret"]
        sim.restart()
        await wait_for(lambda: events == [True, False, False])
        assert client.auth_failed
        assert not client.connected
    finally:
        await client.close()


async def test_refresh_reconnects_without_going_unavailable(simulator, session) -> None:
    sim = simulator()
    client = client_for(sim, session, refresh_interval=0.3)
    events: list[bool] = []
    client.add_connection_listener(events.append)
    await client.connect()
    await asyncio.sleep(1.2)
    assert client.connected
    await client.close()
    assert events == [True, False]
    assert sim.output().count("connected, challenge") >= 3


def failing_ws_connect(session: aiohttp.ClientSession, fail: set[int]) -> list[int]:
    """Make the connection attempts numbered in `fail` (from 0) fail. Returns the attempts."""
    ws_connect = session.ws_connect
    attempts: list[int] = []

    async def connect(*args, **kwargs):
        attempt = len(attempts)
        attempts.append(attempt)
        if attempt in fail:
            raise aiohttp.ClientConnectionError("no answer")
        return await ws_connect(*args, **kwargs)

    session.ws_connect = connect
    return attempts


async def test_refresh_retries_once_without_going_unavailable(simulator, session) -> None:
    """A refresh that fails once is retried before the connection counts as lost."""
    sim = simulator()
    attempts = failing_ws_connect(session, fail={1})
    client = client_for(sim, session, refresh_interval=0.3, reconnect_delays=(0.1,))
    events: list[bool] = []
    client.add_connection_listener(events.append)
    await client.connect()
    await wait_for(lambda: len(attempts) >= 3)
    assert client.connected
    await client.close()
    assert events == [True, False]


async def test_refresh_failing_twice_goes_unavailable(simulator, session) -> None:
    sim = simulator()
    attempts = failing_ws_connect(session, fail={1, 2})
    client = client_for(sim, session, refresh_interval=0.3, reconnect_delays=(0.1,))
    events: list[bool] = []
    client.add_connection_listener(events.append)
    await client.connect()
    await wait_for(lambda: events == [True, False, True])
    assert len(attempts) == 4
    await client.close()


async def test_one_connection_at_a_time(simulator, session) -> None:
    """Reconnects close the old connection first: the controller accepts only four."""
    sim = simulator()
    opened: list[aiohttp.ClientWebSocketResponse] = []
    ws_connect = session.ws_connect

    async def tracking_ws_connect(*args, **kwargs):
        assert all(ws.closed for ws in opened), "a new connection while another is open"
        ws = await ws_connect(*args, **kwargs)
        opened.append(ws)
        return ws

    session.ws_connect = tracking_ws_connect
    client = client_for(sim, session, refresh_interval=0.2)
    await client.connect()
    await asyncio.sleep(1.5)
    await client.close()
    assert len(opened) >= 3
    assert all(ws.closed for ws in opened)
