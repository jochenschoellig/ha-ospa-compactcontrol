"""Wire format of the controller's WebSocket API, without any I/O.

See docs/protocol.md in the Ospa-CompactControl Web S API repository.
"""

import hashlib
import json
from typing import Any

PORT = 56525
PATH = "/user"
HEARTBEAT = '{"code":200,"msg":"heartbeat"}'
HEARTBEAT_INTERVAL = 10.0
PREFIX = "m_"


def url(host: str, port: int = PORT) -> str:
    """The WebSocket URL of a controller."""
    if ":" in host and not host.startswith("["):
        host = f"[{host}]"  # IPv6 literal
    return f"ws://{host}:{port}{PATH}"


def access_key_back(access_key: str, password: str = "") -> str:
    """The login answer: lowercase hex SHA-1 of the challenge followed by the password."""
    return hashlib.sha1((access_key + password).encode("utf-8")).hexdigest()  # noqa: S324


def login_answer(access_key: str, password: str = "") -> str:
    """The frame that answers the login challenge."""
    return json.dumps({"accessKeyBack": access_key_back(access_key, password)})


def datapoints(message: dict[str, Any]) -> dict[str, Any]:
    """The datapoints of a message, by German name without the m_ prefix."""
    return {
        key.removeprefix(PREFIX): value for key, value in message.items() if key.startswith(PREFIX)
    }


def write_frame(datapoint: str, value: Any) -> str:
    """The frame that writes one datapoint."""
    return json.dumps({PREFIX + datapoint: value}, separators=(",", ":"))
