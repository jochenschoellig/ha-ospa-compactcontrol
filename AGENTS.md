# AGENTS.md

Instructions for AI coding agents working on this repository: a Home Assistant custom integration for the
Ospa-CompactControl Web S pool controller, distributed through the Home Assistant Marketplace (HACS). Unofficial,
not affiliated with Ospa.

## Decisions

| | |
|---|---|
| Repository | `jochenschoellig/ha-ospa-compactcontrol`, public, MIT |
| Domain, name | `ospa_compactcontrol`, “Ospa-CompactControl Web S” |
| Distribution | Home Assistant Marketplace (HACS), not Home Assistant core; no separate PyPI package for now |
| `iot_class` | `local_push`: one WebSocket, `ws://<host>:56525/user` |
| Dependencies | none beyond Home Assistant (the client uses aiohttp) |
| Product name | Always “Ospa-CompactControl Web S”, with the hyphen and without ®, in code, documentation and the UI. Only the trademark notice names Ospa and CompactControl separately |
| Discovery | Only Home Assistant's DHCP discovery (hostname `ospamessstation*`). No network scan of our own, not even in the config flow (maintainer's decision, 2026-12-03) |

## Sources

Everything about the controller lives in the API repository
[`jochenschoellig/ospa-compactcontrol-api`](https://github.com/jochenschoellig/ospa-compactcontrol-api). Read its
`AGENTS.md`, `docs/protocol.md`, `docs/datapoints.md`, `docs/commands.md`, `docs/behavior.md`,
`docs/client-guide.md` and `docs/safety.md` before changing the client. Do not duplicate that knowledge here; link
to it. **New findings about the controller go into the API repository**, not into this one.

- `vendor/ospa-compactcontrol-api/` is a pinned copy of the catalog, the simulator and the recorded messages
  (see `vendor/README.md`). Never edit it; update it with `scripts/sync_api.py` from a release of the API
  repository.
- `examples/python/ospa.py` in the API repository is the reference client. The Swift package `OspaKit` in the
  maintainer's app Lido is a second complete client (filter schedule, settling water values, light scenes).

## Layout

| Path | Content |
|---|---|
| `custom_components/ospa_compactcontrol/` | The integration. The domain `ospa_compactcontrol` never changes |
| `custom_components/ospa_compactcontrol/ospa/` | The asyncio client. **No `homeassistant` imports** (a test enforces it), so it can become a PyPI package later |
| `ospa/datapoints.py` | **Generated** from `spec/datapoints.json`. Run `python3 scripts/sync_api.py`, never edit by hand |
| `ospa/commands.py` | The closed list of writes. `OspaClient.write` refuses every other datapoint |
| `tests/` | `pytest-homeassistant` (the package Home Assistant publishes; its version is the Home Assistant version tested against); all tests run against the simulator |
| `scripts/develop` | Home Assistant for development, optionally with the simulator |

## Rules

- **Entity keys and `translation_key` are the English datapoint keys** from `spec/datapoints.json`. They are
  frozen; never invent a second name for a datapoint. The one exception are values the integration derives
  itself, such as `water_values_settling`: their keys must not collide with a datapoint key.
- **One connection per config entry.** The controller accepts at most four. Close it on unload.
- Water values are only meaningful while `water_values_valid` is true: make those sensors unavailable otherwise,
  never record stale values.
- After a pump start the values need minutes to settle (API repository, `docs/behavior.md`). The sensors keep
  showing them meanwhile, so the history shows how the system behaves (maintainer's decision, 2026-12-04); the
  binary sensor `water_values_settling` (`ospa/settling.py`, the same rule as Lido's `SettlingTracker`) is on
  until they settled. Keep its 30-second window: it may end about a minute before the temperature reaches its
  final value, and that is fine (maintainer's decision, 2026-12-05).
- Changes of the filter timer program are not pushed; the client reconnects periodically (`refresh_interval`)
  to get a fresh full state.
- A write is only successful when the controller echoes the value. Never queue writes across reconnects.

## Safety (binding)

- **Never send control or test commands to the real controller.** Allowed: connecting, login handshake,
  heartbeat, listening. Everything else is tested against the simulator.
- **No cover command** in the client or the integration until the maintainer decides otherwise. The recommendation
  is read-only: automations and voice assistants could move the cover without anyone at the pool. See the API
  repository's `docs/safety.md`.
- **Controls only with the option `controls`** (“Allow controls”, off by default; maintainer's decision,
  2026-12-07). Control entities exist only while it is on, and `OspaCoordinator.async_write` refuses every command
  while it is off. Agents never turn it on for an entry of the real controller and never use control entities
  or actions of one, also not in the development instance: only the maintainer tests controls on the real
  controller.
- New commands only from the API repository's `docs/commands.md`, added to `ospa/commands.py` and
  `ALLOWED_DATAPOINTS` together, with a test against the simulator.

## Privacy

The repository is public. Never commit controller credentials, IP or MAC addresses, hostnames of a real network,
captures, diagnostics dumps, UDIDs or an Apple team ID. Use `192.0.2.10` in examples and tests.

## Development

```sh
uv sync                                  # Python 3.14, Home Assistant and the test tools
uv run pytest                            # starts the simulator itself
scripts/develop [--simulator]            # Home Assistant on http://localhost:8123, config in config/
uv run ruff check . && uv run ruff format --check .
python3 scripts/sync_api.py --check      # generated datapoints up to date
uv run scripts/screenshots.py            # README screenshots in docs/images/ (simulator only, ~10 min, Chrome)
```

Language: English for code, comments, commits and documentation.

## Versions and releases

- The version lives in `custom_components/ospa_compactcontrol/manifest.json` and must match the GitHub release.
  Tags `vX.Y.Z`, Semantic Versioning, `0.x` for now. A published GitHub release is required; a tag alone is not
  enough for the Marketplace.
- `CHANGELOG.md` ([Keep a Changelog](https://keepachangelog.com/en/1.1.0/)): add a line under `[Unreleased]` for
  every user-visible change. The release body is shown in Home Assistant's update entity; put required user
  actions first.
- Marketplace requirements: `hacs.json` in the root, brand images in `custom_components/ospa_compactcontrol/brand/`
  (`icon.png` 256×256, `icon@2x.png` 512×512, `dark_` variants; no Ospa logo), HACS action and hassfest passing
  without ignores.
- The brand icons are the app icon of the maintainer's app Lido (`Lido/AppIcon.icon`: own wave artwork, no SF
  Symbol, no Ospa logo), rendered with Icon Composer's `ictool` (`--platform iOS --rendition Default|Dark --width
  512 --height 512 --scale 2`), trimmed to the shape and scaled to 256 and 512 pixels. Re-render them when Lido's
  icon changes.
  Publisher documentation: <https://contributors.home-assistant.io/marketplace/>.

## Working with the maintainer

- Communicate in German.
- Ask only one question per message.
- Commit, push, create repositories, merge and release only when asked.

## Status and open decisions

- Done: client (`ospa/`); config flow (host, password, reauth, reconfigure; DHCP discovery on hostname
  `ospamessstation*` with the MAC address as unique id, set later for entries added by address); coordinator;
  read-only sensors and binary sensors; the settling hint; the filter backwash (`ospa/backwash.py`, recognized: water values invalid while the pump
  runs; no pump start for the settling hint); diagnostics; controls behind the option (target
  temperature, light with scenes, filter mode, filter pump override, action `save_light_scene`); the filter mode sensor; the filter program (`ospa/schedule.py`: calendar `filter_schedule`, timestamp sensors
  `filter_pump_next_start` and `filter_pump_runs_until`, derived keys). Entity unique ids use the entry id, never the MAC address.
- Testing at home: GitHub pre-releases installed on the maintainer's Home Assistant through the Marketplace
  (“Show beta versions”). No local instance against the real controller any more (maintainer's decision,
  2026-12-16); `scripts/develop` only with the simulator.
- Released: 0.2.0 (2026-12-30: filter mode control); 0.1.2 (2026-12-29: reauthentication after a connection loss); 0.1.1 (2026-12-21: Marketplace category and connectivity); 0.1.0 (2026-12-21), the first release, with the controls off by default (maintainer's decision,
  2026-12-15); pre-releases 0.1.0b1 to 0.1.0b3 ran on the maintainer's Home Assistant before. Pre-releases: the
  version in `manifest.json` is `X.Y.ZbN`, the tag `vX.Y.ZbN`, published with `--prerelease`; `CHANGELOG.md`
  keeps the changes under `[Unreleased]` until the final release.
- Marketplace catalog: added 2026-12-29 (hacs/default#16932, file `integration`). Manifest `categories`
  `water.pools_spas` and `connectivity` `network`; issue forms in `.github/ISSUE_TEMPLATE/`.
- 1.0.0 (maintainer's decision, 2026-12-21) only when the integration ran for some weeks without a breaking change
  on at least one more installation besides the maintainer's, and the open decisions (cover, settling hint for
  chlorine and pH) are made. Until then `0.x`: entity ids, options and actions may still change.
- Every published release gets `ospa_compactcontrol.zip` attached by `.github/workflows/release.yaml` (it checks
  that `manifest.json` matches the tag). HACS installs that ZIP (`zip_release` in `hacs.json`), so GitHub counts
  downloads per release; they include updates and repeated downloads.
- Controls: target temperature (`number`), light (`light`, scenes as effects), filter mode (`select` `filter_mode`:
  on, off, program; the sensor `filter_mode` stays, also with controls), filter pump override (`select`:
  program, on, off; only while `filter_mode` is 2), action `save_light_scene` (scene colors are saved through
  an action, not a color picker on the light: in Home Assistant a color means “shine like this now”, and
  automations must not overwrite stored scenes; maintainer's decision, 2026-12-07). Not offered: the dimmer and gutter cleaning (unverified
  commands), acknowledging alarms (a person decides). The cover is read-only at most (`cover_last_button`).
