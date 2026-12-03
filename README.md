# Ospa CompactControl for Home Assistant

A Home Assistant integration for the **Ospa-CompactControl® Web S** pool controller: water temperature, pH, redox,
chlorine, faults and warnings, filter pump, light and target temperature, over the controller's local WebSocket
(local push, no cloud).

> [!IMPORTANT]
> **Unofficial.** Not made, endorsed or supported by Ospa Schwimmbadtechnik. Ospa and CompactControl are trademarks
> of their respective owners. The integration relies on the reverse-engineered
> [Ospa CompactControl API documentation](https://github.com/jochenschoellig/ospa-compactcontrol-api) and may break
> with firmware updates.

## Status

**In development, not usable yet.** The client is done and tested against a simulated controller; the config flow
and the entities follow. The first release will only read.

## Safety

The controller switches real equipment. The integration only sends the documented commands, waits for the
controller's confirmation of each, and **does not control the pool cover**: a moving cover can trap and drown people, and
Home Assistant automations or voice assistants could move it without anyone at the pool.

Never expose the controller to the internet. It uses unencrypted connections and often no password.

<!-- ha-marketplace:exclude-start -->
## Development

Requires [uv](https://docs.astral.sh/uv/). Tests never talk to a real controller: they start the simulator from
the API repository (`vendor/`).

```sh
uv sync
uv run pytest
uv run ruff check . && uv run ruff format --check .
```

See [AGENTS.md](AGENTS.md) for the layout and the rules.
<!-- ha-marketplace:exclude-end -->

## License

[MIT](LICENSE). The license grants no rights to the names Ospa and CompactControl.
