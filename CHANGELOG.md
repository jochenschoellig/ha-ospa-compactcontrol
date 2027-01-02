# Changelog

All notable changes to this integration, following [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and
[Semantic Versioning](https://semver.org).

## [Unreleased]

### Added

- Calendar “Filter program”: every run of the filter pump by the controller's timer program, for dashboards and
  calendar triggers. Read only; changes on the controller's display arrive with the hourly refresh.
- Sensors “Filter pump next start” and “Filter pump runs until”: when the timer program starts the stopped pump or
  stops the running one, also after a temporary override. Unknown outside the timer program.

## [0.2.0] - 2026-12-30

### Added

- Control “Filter mode” (`select`, only with controls allowed): on, off or timer program, as on the controller's
  display; before, it could only be changed there. Off stops the filter pump whatever the timer program says, and
  with it filtering and heating. Based on version 0.6.0 of the Ospa-CompactControl Web S API documentation.

## [0.1.2] - 2026-12-29

### Fixed

- Home Assistant asks for the password again when the controller refuses it after the connection was lost.
  Before, the entities stayed unavailable until a restart or Reconfigure.

## [0.1.1] - 2026-12-21

### Changed

- The Marketplace lists the integration under Water > Pools & spas, connected over the local network.

## [0.1.0] - 2026-12-21

The first release.

### Added

- Asyncio client for the controller's WebSocket API: login, heartbeat, full state and changes, reconnect, periodic
  refresh (retried once before the entities become unavailable), confirmed writes from a closed list of commands
  (target temperature, light, select and save a light scene, filter pump override). Based on version 0.3.0 of the
  Ospa-CompactControl Web S API documentation.
- Setup by address and password, or found automatically through DHCP; reauthentication and reconfiguration.
- Sensors for water temperature, pH, redox and chlorine (unavailable while the filter pump is off and the probes do
  not measure) and the targets for pH, redox and chlorine. The redox target exists only while the controller
  regulates by redox; entities of equipment the installation does not have are not created, and the integration
  reloads when that changes at the controller.
- Binary sensors for filter pump, heating (“Heating”/“Off”), fresh water refill, gutter cleaning, half load, collective fault and
  warning, and every single fault and warning (diagnostic entities).
- Binary sensor “Filter backwash”: on while a filter backwash runs, recognized from the water values turning invalid
  while the pump keeps running. The water values after a backwash no longer count as settling.
- Sensor “Filter mode”: on, off or timer program, as set on the controller's display.
- Binary sensor “Water values settling”: on after a pump start until the water values have settled. The water value
  sensors keep showing the values meanwhile.
- Option “Allow controls”, off by default. With it: target temperature (`number`), the light with its scenes as
  effects (`light`) and the temporary filter pump override (`select`, only while the controller follows its timer
  program). Without it the integration sends no commands.
- Action “Save light scene” (`ospa_compactcontrol.save_light_scene`): stores new colors, white, color change and
  speed in one of the six scenes. Only with DMX light control and with controls allowed.
- Diagnostics without address, password or installation name.
- English and German translations.

[Unreleased]: https://github.com/jochenschoellig/ha-ospa-compactcontrol/compare/v0.2.0...HEAD
[0.2.0]: https://github.com/jochenschoellig/ha-ospa-compactcontrol/compare/v0.1.2...v0.2.0
[0.1.2]: https://github.com/jochenschoellig/ha-ospa-compactcontrol/compare/v0.1.1...v0.1.2
[0.1.1]: https://github.com/jochenschoellig/ha-ospa-compactcontrol/compare/v0.1.0...v0.1.1
[0.1.0]: https://github.com/jochenschoellig/ha-ospa-compactcontrol/releases/tag/v0.1.0
