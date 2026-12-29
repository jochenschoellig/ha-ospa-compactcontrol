"""Asyncio client for the Ospa-CompactControl Web S.

A port of examples/python/ospa.py from the Ospa-CompactControl Web S API repository, on aiohttp.
It keeps exactly one connection: the controller accepts only four at once.
"""

import asyncio
import contextlib
import json
import logging
from collections.abc import Callable
from typing import Any

import aiohttp

from . import protocol
from .commands import ALLOWED_DATAPOINTS, Command
from .datapoints import BY_KEY
from .exceptions import (
    OspaAuthError,
    OspaCommandTimeoutError,
    OspaConnectionError,
    OspaNotConnectedError,
)

_LOGGER = logging.getLogger(__name__)

CONNECT_TIMEOUT = 10.0  # TCP, WebSocket handshake and login
FULL_STATE_QUIET = 0.5  # the full state is complete after this much silence
FULL_STATE_TIMEOUT = 5.0
RECONNECT_DELAYS = (3.0, 10.0, 30.0, 60.0)  # the controller's web app retries every 3 s

StateListener = Callable[[dict[str, Any]], None]
ConnectionListener = Callable[[bool], None]


class OspaClient:
    """One logged-in connection to a controller, reconnecting on its own.

    `state` holds every datapoint by its German name without the m_ prefix. Listeners get each
    message's datapoints after they were merged into `state`, and every change of the
    connection status. After a wrong password the client stops; `auth_failed` is then true and
    the connection listeners get False, also when the connection was already reported lost.
    """

    def __init__(
        self,
        host: str,
        password: str = "",
        *,
        session: aiohttp.ClientSession,
        port: int = protocol.PORT,
        heartbeat_interval: float = protocol.HEARTBEAT_INTERVAL,
        refresh_interval: float | None = None,
        reconnect_delays: tuple[float, ...] = RECONNECT_DELAYS,
    ) -> None:
        """Set up the client; `connect` opens the connection.

        `refresh_interval`: reconnect after this many seconds to receive a fresh full state,
        because changes of the filter timer program are not pushed.
        """
        self.host = host
        self.port = port
        self._password = password
        self._session = session
        self._heartbeat_interval = heartbeat_interval
        self._refresh_interval = refresh_interval
        self._reconnect_delays = reconnect_delays
        self.state: dict[str, Any] = {}
        self.auth_failed = False
        self._ws: aiohttp.ClientWebSocketResponse | None = None
        self._connected = False
        self._task: asyncio.Task[None] | None = None
        self._state_listeners: list[StateListener] = []
        self._connection_listeners: list[ConnectionListener] = []
        self._waiters: list[tuple[Command, asyncio.Future[Any]]] = []

    # --- public API ---------------------------------------------------------------------------

    @property
    def connected(self) -> bool:
        """True while logged in."""
        return self._connected

    def get(self, key: str) -> Any:
        """The value of a datapoint by its English key, None if not reported (yet)."""
        return self.state.get(BY_KEY[key].name)

    async def connect(self) -> None:
        """Connect, log in and receive the full state, then keep the connection in the background.

        Raises OspaAuthError for a wrong password and OspaConnectionError if the controller
        cannot be reached; in both cases nothing keeps running.
        """
        if self._task is not None:
            raise RuntimeError("already connected")
        ws = await self._open()
        self._set_connected(True)
        self._task = asyncio.create_task(self._run(ws), name=f"ospa {self.host}")

    async def close(self) -> None:
        """Close the connection and stop reconnecting."""
        if self._task is not None:
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._task
            self._task = None
        await self._close_ws()
        self._set_connected(False)

    def add_state_listener(self, listener: StateListener) -> Callable[[], None]:
        """Call `listener` with the datapoints of every message. Returns a remove function."""
        self._state_listeners.append(listener)
        return lambda: self._state_listeners.remove(listener)

    def add_connection_listener(self, listener: ConnectionListener) -> Callable[[], None]:
        """Call `listener` with True or False when the connection status changes.

        Also with False when a reconnect is refused for the password, while already disconnected.
        """
        self._connection_listeners.append(listener)
        return lambda: self._connection_listeners.remove(listener)

    async def write(self, command: Command, timeout: float = 5.0) -> Any:
        """Send a command and wait until the controller confirms it. Returns the reported value.

        This switches real equipment. Raises OspaNotConnectedError, OspaCommandNotAllowedError
        or OspaCommandTimeoutError. Commands are never queued across reconnects.
        """
        if command.datapoint not in ALLOWED_DATAPOINTS:
            raise ValueError(f"{command.datapoint} is not in the list of allowed commands")
        ws = self._ws
        if ws is None or not self._connected:
            raise OspaNotConnectedError("not connected to the controller")
        command.check(self.state)
        future: asyncio.Future[Any] = asyncio.get_running_loop().create_future()
        waiter = (command, future)
        self._waiters.append(waiter)
        try:
            await ws.send_str(protocol.write_frame(command.datapoint, command.value))
            async with asyncio.timeout(timeout):
                return await future
        except TimeoutError as err:
            raise OspaCommandTimeoutError(
                f"{command.datapoint} was not confirmed within {timeout} s"
            ) from err
        except (aiohttp.ClientError, ConnectionError) as err:
            raise OspaNotConnectedError("connection lost while sending") from err
        finally:
            self._waiters.remove(waiter)

    # --- connection ---------------------------------------------------------------------------

    async def _open(self) -> aiohttp.ClientWebSocketResponse:
        """Open the WebSocket, log in and read the full state."""
        try:
            async with asyncio.timeout(CONNECT_TIMEOUT):
                ws = await self._session.ws_connect(
                    protocol.url(self.host, self.port),
                    origin=f"http://{self.host}",
                    autoping=True,
                    heartbeat=None,
                )
        except (aiohttp.ClientError, OSError, TimeoutError) as err:
            raise OspaConnectionError(f"cannot connect to {self.host}: {err}") from err
        try:
            async with asyncio.timeout(CONNECT_TIMEOUT):
                challenge = await self._receive(ws)
                if "accessKey" not in challenge:
                    raise OspaConnectionError(f"no login challenge from {self.host}")
                await ws.send_str(
                    protocol.login_answer(str(challenge["accessKey"]), self._password)
                )
                while "accessAllowed" not in (reply := await self._receive(ws)):
                    pass
            if reply["accessAllowed"] is not True:
                self.auth_failed = True
                raise OspaAuthError(f"{self.host} refused the password")
            self.auth_failed = False
            await self._read_full_state(ws)
        except TimeoutError as err:
            await ws.close()
            raise OspaConnectionError(f"no login or state from {self.host}") from err
        except BaseException:
            await ws.close()
            raise
        _LOGGER.debug("Logged in to %s, %d datapoints", self.host, len(self.state))
        self._ws = ws
        return ws

    async def _read_full_state(self, ws: aiohttp.ClientWebSocketResponse) -> None:
        """Merge messages until the controller has been quiet for a moment."""
        loop = asyncio.get_running_loop()
        deadline = loop.time() + FULL_STATE_TIMEOUT
        received = False
        while (remaining := deadline - loop.time()) > 0:
            wait = min(FULL_STATE_QUIET, remaining) if received else remaining
            try:
                async with asyncio.timeout(wait):
                    message = await self._receive(ws)
            except TimeoutError:
                if received:
                    return
                break
            if protocol.datapoints(message):
                received = True
                self._handle(message)
        if not received:
            raise TimeoutError

    async def _receive(self, ws: aiohttp.ClientWebSocketResponse) -> dict[str, Any]:
        """The next JSON object from the controller."""
        while True:
            msg = await ws.receive()
            if msg.type is aiohttp.WSMsgType.TEXT:
                try:
                    message = json.loads(msg.data)
                except ValueError:
                    _LOGGER.debug("Ignoring a frame that is not JSON: %.80s", msg.data)
                    continue
                if isinstance(message, dict):
                    return message
            elif msg.type in (
                aiohttp.WSMsgType.CLOSE,
                aiohttp.WSMsgType.CLOSING,
                aiohttp.WSMsgType.CLOSED,
                aiohttp.WSMsgType.ERROR,
            ):
                raise OspaConnectionError(f"{self.host} closed the connection")

    async def _run(self, ws: aiohttp.ClientWebSocketResponse) -> None:
        """Read messages; reconnect when the connection is lost or due for a refresh."""
        attempt = 0
        while True:
            refresh = await self._read(ws)
            await self._close_ws()
            if not refresh:
                self._set_connected(False)
            # Now and then the controller does not answer a reconnect right after the previous
            # connection was closed, but does a few seconds later. A refresh retries once before
            # it reports the connection as lost.
            retry_refresh = refresh
            while True:
                if not refresh:
                    delay = self._reconnect_delays[min(attempt, len(self._reconnect_delays) - 1)]
                    attempt += 1
                    await asyncio.sleep(delay)
                try:
                    ws = await self._open()
                except OspaAuthError:
                    _LOGGER.warning("%s refused the password, not reconnecting", self.host)
                    # Usually the connection was reported lost already: tell the listeners anyway,
                    # so they see `auth_failed` and can ask for the password.
                    self._set_connected(False, always_notify=True)
                    return
                except OspaConnectionError as err:
                    if retry_refresh:
                        _LOGGER.debug("Refreshing %s failed, trying again: %s", self.host, err)
                        retry_refresh = False
                        await asyncio.sleep(self._reconnect_delays[0])
                        continue
                    _LOGGER.debug("Reconnecting to %s failed: %s", self.host, err)
                    self._set_connected(False)
                    refresh = False
                    continue
                attempt = 0
                self._set_connected(True)
                break

    async def _read(self, ws: aiohttp.ClientWebSocketResponse) -> bool:
        """Read and handle messages until the connection ends. True if ended for a refresh."""
        heartbeat = asyncio.create_task(self._heartbeat(ws))
        try:
            async with asyncio.timeout(self._refresh_interval):
                while True:
                    self._handle(await self._receive(ws))
        except TimeoutError:
            _LOGGER.debug("Reconnecting to %s for a fresh full state", self.host)
            return True
        except (OspaConnectionError, aiohttp.ClientError, ConnectionError) as err:
            _LOGGER.debug("Connection to %s lost: %s", self.host, err)
            return False
        finally:
            heartbeat.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await heartbeat

    async def _heartbeat(self, ws: aiohttp.ClientWebSocketResponse) -> None:
        """Without a message for about 5 minutes the controller closes the connection."""
        with contextlib.suppress(aiohttp.ClientError, ConnectionError):
            while True:
                await asyncio.sleep(self._heartbeat_interval)
                await ws.send_str(protocol.HEARTBEAT)

    async def _close_ws(self) -> None:
        ws, self._ws = self._ws, None
        if ws is not None and not ws.closed:
            with contextlib.suppress(aiohttp.ClientError, ConnectionError):
                await ws.close()
        for _command, future in self._waiters:
            if not future.done():
                future.set_exception(OspaNotConnectedError("connection lost"))

    # --- messages -----------------------------------------------------------------------------

    def _handle(self, message: dict[str, Any]) -> None:
        changes = protocol.datapoints(message)
        if not changes:
            return
        self.state.update(changes)
        for command, future in self._waiters:
            if (
                not future.done()
                and command.confirm in changes
                and command.is_confirmed_by(changes[command.confirm])
            ):
                future.set_result(changes[command.confirm])
        for listener in list(self._state_listeners):
            listener(changes)

    def _set_connected(self, connected: bool, *, always_notify: bool = False) -> None:
        if connected == self._connected and not always_notify:
            return
        self._connected = connected
        for listener in list(self._connection_listeners):
            listener(connected)
