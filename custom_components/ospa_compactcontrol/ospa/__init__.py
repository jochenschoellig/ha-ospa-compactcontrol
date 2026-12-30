"""Client for the local WebSocket API of the Ospa-CompactControl Web S pool controller.

This package must not import Home Assistant, so it can become a library of its own later.
Protocol documentation: https://github.com/jochenschoellig/ospa-compactcontrol-api
"""

from .backwash import BackwashTracker
from .client import OspaClient
from .commands import (
    Command,
    FilterMode,
    FilterOverride,
    save_light_scene,
    select_light_scene,
    set_filter_mode,
    set_filter_override,
    set_light,
    set_target_temperature,
)
from .datapoints import API_VERSION, BY_KEY, BY_NAME, DATAPOINTS, Datapoint
from .exceptions import (
    OspaAuthError,
    OspaCommandNotAllowedError,
    OspaCommandTimeoutError,
    OspaConnectionError,
    OspaError,
    OspaNotConnectedError,
)
from .settling import Corridor, SettlingTracker

__all__ = [
    "API_VERSION",
    "BY_KEY",
    "BY_NAME",
    "DATAPOINTS",
    "BackwashTracker",
    "Command",
    "Corridor",
    "Datapoint",
    "FilterMode",
    "FilterOverride",
    "OspaAuthError",
    "OspaClient",
    "OspaCommandNotAllowedError",
    "OspaCommandTimeoutError",
    "OspaConnectionError",
    "OspaError",
    "OspaNotConnectedError",
    "SettlingTracker",
    "save_light_scene",
    "select_light_scene",
    "set_filter_mode",
    "set_filter_override",
    "set_light",
    "set_target_temperature",
]
