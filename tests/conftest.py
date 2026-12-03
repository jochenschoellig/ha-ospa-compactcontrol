"""Shared fixtures: the simulated controller from the API repository."""

import json
import socket
import subprocess
import sys
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

API = Path(__file__).resolve().parent.parent / "vendor" / "ospa-compactcontrol-api"
SIMULATOR = API / "simulator" / "ospa_simulator.py"
MESSAGES = API / "examples" / "messages"


@dataclass
class Simulator:
    """A running simulator process. `output` returns what it logged so far."""

    host: str
    port: int
    process: subprocess.Popen[str]
    args: list[str]

    def output(self) -> str:
        self.stop()
        return self.process.stdout.read() if self.process.stdout else ""

    def stop(self) -> None:
        if self.process.poll() is None:
            self.process.terminate()
            self.process.wait(timeout=5)

    def restart(self) -> None:
        """Stop and start again on the same port, as after a power cut."""
        self.stop()
        self.process = _start(self.port, self.args)


def _free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def _start(port: int, args: list[str]) -> subprocess.Popen[str]:
    process = subprocess.Popen(
        [sys.executable, "-u", str(SIMULATOR), "--port", str(port), *args],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        try:
            socket.create_connection(("127.0.0.1", port), timeout=0.2).close()
        except OSError:
            if process.poll() is not None:
                raise RuntimeError("simulator exited") from None
            time.sleep(0.05)
        else:
            return process
    process.kill()
    raise RuntimeError("simulator did not start")


@pytest.fixture
def simulator(socket_enabled: None) -> Iterator[Callable[..., Simulator]]:
    """Start simulators: simulator(summer=True, password="secret", ignore_writes=True).

    The Home Assistant test plugin blocks sockets; `socket_enabled` allows them, still only
    to 127.0.0.1.
    """
    started: list[Simulator] = []

    def start(summer: bool = False, password: str = "", ignore_writes: bool = False) -> Simulator:
        args = ["--summer"] * summer + ["--ignore-writes"] * ignore_writes
        args += ["--password", password] if password else []
        port = _free_port()
        sim = Simulator("127.0.0.1", port, _start(port, args), args)
        started.append(sim)
        return sim

    yield start
    for sim in started:
        sim.stop()
        if sim.process.stdout:
            sim.process.stdout.close()


def load_messages(name: str) -> list[dict[str, Any]]:
    """The frames of an example from examples/messages, as dicts with t, dir and data."""
    lines = (MESSAGES / name).read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines if line.strip()]


@pytest.fixture
def mock_entry_data() -> Callable[[Simulator], dict[str, Any]]:
    """Config entry data that points to a simulator."""

    def data(sim: Simulator, password: str = "") -> dict[str, Any]:
        return {"host": sim.host, "password": password, "port": sim.port}

    return data
