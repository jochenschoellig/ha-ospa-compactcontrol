"""Constants of the Ospa CompactControl integration."""

from .ospa.protocol import PORT

DOMAIN = "ospa_compactcontrol"

DEFAULT_NAME = "Ospa CompactControl"
DEFAULT_PORT = PORT
MANUFACTURER = "Ospa"
MODEL = "CompactControl Web S"

# Changes of the filter timer program are not pushed; a reconnect brings a fresh full state.
REFRESH_INTERVAL = 3600.0
