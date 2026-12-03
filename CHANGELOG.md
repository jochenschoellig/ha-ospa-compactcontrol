# Changelog

All notable changes to this integration, following [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and
[Semantic Versioning](https://semver.org).

## [Unreleased]

### Added

- Asyncio client for the controller's WebSocket API: login, heartbeat, full state and changes, reconnect, periodic
  refresh, confirmed writes from a closed list of commands (target temperature, light, light scene, filter pump
  override). Based on version 0.3.0 of the Ospa CompactControl API documentation.
