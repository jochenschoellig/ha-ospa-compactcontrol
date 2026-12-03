"""Constants of the Ospa-CompactControl Web S integration."""

from .ospa.protocol import PORT

DOMAIN = "ospa_compactcontrol"

DEFAULT_NAME = "Ospa-CompactControl Web S"
DEFAULT_PORT = PORT
MANUFACTURER = "Ospa"
MODEL = "Ospa-CompactControl Web S"

# Changes of the filter timer program are not pushed; a reconnect brings a fresh full state.
REFRESH_INTERVAL = 3600.0
