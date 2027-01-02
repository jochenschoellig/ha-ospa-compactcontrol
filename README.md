# Ospa-CompactControl Web S for Home Assistant

**Your pool, in Home Assistant.** Water temperature, pH, redox and chlorine, the filter pump, the heating, the fresh
water refill and every fault, straight from your Ospa-CompactControl Web S, over your own network. No cloud, no
account, and changes arrive the moment the controller reports them.

[![Latest release](https://img.shields.io/github/v/release/jochenschoellig/ha-ospa-compactcontrol)](https://github.com/jochenschoellig/ha-ospa-compactcontrol/releases)
[![Tests](https://github.com/jochenschoellig/ha-ospa-compactcontrol/actions/workflows/tests.yaml/badge.svg)](https://github.com/jochenschoellig/ha-ospa-compactcontrol/actions/workflows/tests.yaml)
[![Home Assistant 2026.3 or newer](https://img.shields.io/badge/Home%20Assistant-2026.3%2B-41bdf5.svg)](#get-it)

![The pool's device page in Home Assistant: filter mode, filter pump override, light and target temperature as controls; chlorine, fault, filter mode, filter pump, fresh water refill, half load and heating as sensors; the activity log with the pump start and the settling hint.](https://raw.githubusercontent.com/jochenschoellig/ha-ospa-compactcontrol/main/docs/images/device.png)

> [!IMPORTANT]
> **Unofficial.** Not made, endorsed or supported by Ospa Schwimmbadtechnik. Ospa and CompactControl are trademarks
> of their respective owners. The integration relies on the reverse-engineered
> [Ospa-CompactControl Web S API documentation](https://github.com/jochenschoellig/ospa-compactcontrol-api) and may
> break with firmware updates.

## What you get

**🌡️ Water values you can trust.** Water temperature, pH, redox and chlorine, with their targets. The probes only
measure while the filter pump runs: the rest of the time the values are unavailable instead of stale, so your
history and statistics never show water that stood in the pipes for hours.

**⏳ It tells you when the water has settled.** Right after the pump starts, the probes still measure the water from
the pipes and the equipment room: the temperature can fall from 21 °C to the pool's 5 °C within minutes. **Water
values settling** is on until the values are steady. The sensors keep showing them meanwhile, so the history shows
how your pool behaves.

![History of a pump start: the filter pump starts running, the water temperature climbs within two minutes from 21 °C to its steady value, and Water values settling is on from the start until the values are steady three minutes later.](https://raw.githubusercontent.com/jochenschoellig/ha-ospa-compactcontrol/main/docs/images/history.png)

**⚙️ What the system is doing.** Filter pump, filter backwash, heating, fresh water refill, gutter cleaning and half
load, as they happen. Automate around them: get a message when the heating starts, or count how long the fresh
water ran.

**🗓️ The filter program in your calendar.** The controller's timer program shows up as a calendar, one event for
each run of the filter pump, and two sensors tell when the pump starts next and how long it runs: “starts at 12:00”,
“runs until 14:00”. Read only: the program stays on the controller's display.

**🚨 Every fault and warning.** One **Fault** and one **Warning** for the dashboard, plus all 42 single ones on the
device page: leak detected, dry-run protection, chlorine supply low, pH minus empty and the rest.

**🎛️ Controls, when you want them.** Off by default. Allow them and you get the target temperature, the underwater
light with its color scenes, the filter mode (on, off or timer program) and the filter pump on or off until the next
program start. Each command counts only once the controller confirms it. [Allow controls](#allow-controls)

**🔎 Found by itself.** Home Assistant finds the controller on your network and asks whether to set it up.

## Safe by design

- **Read-only until you decide otherwise.** Without the option **Allow controls** the integration sends no command at
  all.
- **Never the pool cover.** A moving cover can trap and drown people, and automations or voice assistants could move
  it without anyone at the pool. The integration cannot open or close it, not even with controls allowed.
- **Only documented commands, each one confirmed.** If the controller does not confirm a command within 5 seconds,
  Home Assistant shows an error. Nothing is queued to be sent later.
- **Local only.** Home Assistant talks to the controller on your network. Never expose the controller to the
  internet: it uses unencrypted connections and often no password.

## Get it

You need:

- an Ospa-CompactControl Web S in the same network as Home Assistant. If its web app opens in your browser at
  `http://<address of the controller>/`, the integration can reach it too;
- Home Assistant 2026.3 or newer;
- the controller's password, if its web app asks for one. Most controllers have none.

<!-- ha-marketplace:exclude-start -->
[![Open this repository in the Marketplace of your Home Assistant.](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=jochenschoellig&repository=ha-ospa-compactcontrol&category=integration)

1. Select the button above, or open the Marketplace (HACS on Home Assistant 2026.10 and older) and search for
   **Ospa-CompactControl Web S**.
2. Select **Download**, then restart Home Assistant.
<!-- ha-marketplace:exclude-end -->

## Set it up

Home Assistant usually finds the controller by itself: **Settings** > **Devices & services** shows
**Ospa-CompactControl Web S** as discovered. Select **Add**, enter the password if the controller has one, and select
**Submit**.

Not found? Select **Add integration**, search for **Ospa-CompactControl Web S** and enter the controller's address.

[![Add the Ospa-CompactControl Web S to your Home Assistant.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=ospa_compactcontrol)

> [!TIP]
> Give the controller a fixed address in your router (a DHCP reservation). If the address changes anyway, Home
> Assistant updates it when it finds the controller again, or you change it with **Reconfigure**.

## Allow controls

1. Go to **Settings** > **Devices & services** > **Ospa-CompactControl Web S**.
2. Select **Configure** (⚙️) on the controller's entry. The dialog shows the controller's address: check it if you
   have more than one.
3. Turn on **Allow controls** and select **Submit**.

The control entities appear at once. Turn the option off and they are gone again.

> [!WARNING]
> Controls switch real equipment at the pool, also from automations, scripts and voice assistants. Think about who
> can trigger them before you allow them.

![The options dialog: controller at 127.0.0.1, a note that controls switch real equipment and never the pool cover, and the checkbox Allow controls.](https://raw.githubusercontent.com/jochenschoellig/ha-ospa-compactcontrol/main/docs/images/options.png)

## Entities

### Water

| Entity | Shows |
|---|---|
| Water temperature, pH, Redox, Chlorine | The measured values; unavailable while the filter pump is off |
| Target pH, Target redox, Target chlorine | The targets set on the controller. Target redox only while the controller regulates by redox |
| Water values valid | Whether the probes measure right now (diagnostic) |
| Water values settling | On after a pump start until the values are steady |

### System

| Entity | Shows |
|---|---|
| Filter pump | Running or not |
| Filter backwash | On while the filter backwash runs, recognized from the water values (see below) |
| Filter mode | **On**, **Off** or **Timer program**, as set on the controller's display or with the control below |
| Filter program | A calendar: every run of the filter pump by the timer program, as set on the controller. Changes on the display arrive within an hour (see [How it stays up to date](#how-it-stays-up-to-date)) |
| Filter pump next start | When the timer program starts the stopped pump; also after **Temporarily off**. Unknown while the pump runs and outside the timer program |
| Filter pump runs until | When the timer program stops the running pump; after **Temporarily on** the end of the next run. Unknown while the pump is off and outside the timer program |
| Heating | Heating or off |
| Fresh water refill | The fresh water valve is open |
| Gutter cleaning | Running or not; only on installations with a surge tank |
| Half load | The filter pump runs at half load |
| Fault, Warning | Any fault or warning of the controller |
| 42 single faults and warnings | Which one (diagnostic). Those of a second to fourth electrolysis unit are disabled by default |

### Controls

Only with [**Allow controls**](#allow-controls).

| Entity | Does |
|---|---|
| Target temperature | 3 to 38 °C in steps of 0.2 °C |
| Light | On and off. With DMX light control the six scenes are its effects: choosing one also switches the light on |
| Filter mode | **On** (the pump runs continuously), **Off** or **Timer program**, as on the controller's display. **Off** stops filtering, and the heating only runs while the pump runs: don't leave a pool in use switched off |
| Filter pump override | **Timer program**, **Temporarily on** or **Temporarily off**, until the next start of the timer program. Only while the filter mode is **Timer program** |

## Actions

### Save light scene

`ospa_compactcontrol.save_light_scene` stores new colors in one of the six scenes. It neither selects the scene nor
switches the light on. Only with DMX light control and with controls allowed.

![The light's dialog: on, with the effect Scene 3.](https://raw.githubusercontent.com/jochenschoellig/ha-ospa-compactcontrol/main/docs/images/light.png)

| Field | Value |
|---|---|
| `scene` | `scene_1` to `scene_6` |
| `rgb_color` | Red, green and blue, 0 to 255 each |
| `white` | 0 to 255, default 0 |
| `color_change` | `true` to cycle through colors, default `false` |
| `speed` | Speed of the color change, 0 (slow) to 255 (fast), default 0 |

```yaml
action: ospa_compactcontrol.save_light_scene
target:
  entity_id: light.pool_light
data:
  scene: scene_2
  rgb_color: [0, 80, 255]
  white: 40
```

To pick a color while watching the pool, the controller's own web app is handier: it previews every color as you
drag.

## Examples

**Tell me when the water values have settled**, the right moment to read them after the pump starts:

```yaml
triggers:
  - trigger: state
    entity_id: binary_sensor.pool_water_values_settling
    from: "on"
    to: "off"
actions:
  - action: notify.notify
    data:
      message: >
        Pool: {{ states('sensor.pool_water_temperature') }} °C,
        pH {{ states('sensor.pool_ph') }}
```

**Stop the filter pump when a water leak sensor reports water**, for example in the equipment room. Needs
[**Allow controls**](#allow-controls). Switch the filter mode back to **Timer program** yourself once the leak is
fixed: an automation should not start the pump again on its own.

```yaml
triggers:
  - trigger: state
    entity_id: binary_sensor.equipment_room_water_leak
    to: "on"
actions:
  - action: select.select_option
    target:
      entity_id: select.pool_filter_mode
    data:
      option: "off"
  - action: notify.notify
    data:
      message: Water in the equipment room. The pool's filter pump is switched off.
```

**Remind me before the filter pump starts**, with the filter program's calendar:

```yaml
triggers:
  - trigger: calendar
    event: start
    entity_id: calendar.pool_filter_program
    offset: "-0:10:00"
actions:
  - action: notify.notify
    data:
      message: The pool's filter pump starts in 10 minutes.
```

**Tell me about every fault:**

```yaml
triggers:
  - trigger: state
    entity_id: binary_sensor.pool_fault
    to: "on"
actions:
  - action: notify.notify
    data:
      message: The pool controller reports a fault. Check the device page for which one.
```

## How it stays up to date

The controller pushes every change over one WebSocket connection, usually within a second. Changes of the filter
timer program are the exception: the controller does not push them, so the integration reconnects once an hour for
a fresh copy of everything. That takes a moment and does not make the entities unavailable.

If the connection drops, the entities become unavailable and the integration reconnects by itself.

## Known limitations

- **No pool cover**, on purpose: see [Safe by design](#safe-by-design).
- **Not offered:** the dimmer and the gutter cleaning (their commands were never tested on a real controller), and
  acknowledging alarms (a person at the pool should decide that).
- **Four connections at most.** The controller accepts four at a time, including its web app in a browser and other
  apps. Home Assistant uses one per controller.
- **Filter backwash** is recognized, not reported: the controller has no datapoint for it, and the schedule set on
  its display is not readable. The sensor is on while the water values are invalid although the filter pump keeps
  running, which is how a backwash shows (about three minutes).
- **Filter program:** the controller's clock is taken to run in Home Assistant's time zone. The filter backwash is
  not in the calendar: its schedule is set on the display and the controller does not report it.
- **Scene names** are always **Scene 1** to **Scene 6**: the controller does not report the names its web app shows.
- **Firmware.** Developed and tested with one installation. Other firmware versions may report other values; please
  [open an issue](https://github.com/jochenschoellig/ha-ospa-compactcontrol/issues) with your diagnostics if
  something looks wrong.

## Troubleshooting

<details>
<summary><b>“Failed to connect” during setup</b></summary>

- Open `http://<address of the controller>/` in a browser on the same network. If the web app does not load, Home
  Assistant cannot reach the controller either: check the address and the network.
- Close other apps and browser tabs connected to the controller. It accepts four connections.
</details>

<details>
<summary><b>The water values are unavailable</b></summary>

That is normal while the filter pump is off: the probes only measure while water flows through them. They come
back a few seconds after the pump starts.
</details>

<details>
<summary><b>“The controller refused the password”</b></summary>

The password on the controller was changed. Home Assistant asks for the new one under **Settings** > **Devices &
services**: select **Reconfigure** there and enter it.
</details>

<details>
<summary><b>The light, target temperature, filter mode or filter pump override is missing</b></summary>

Controls are off: [allow them](#allow-controls). The light also needs an installed underwater light, its scenes need
DMX light control.
</details>

<details>
<summary><b>A command fails with “The controller did not confirm the command”</b></summary>

The controller did not report the new value within 5 seconds. Check that it is reachable, and try again. The filter
pump override is only allowed while the filter mode is **Timer program**: set the filter mode to **Timer program**
first.
</details>

### Diagnostics

Select **Download diagnostics** on the device page and attach the file to your issue. It contains what the controller
reports, without the address, the password and the installation's name.

## Remove the integration

1. Go to **Settings** > **Devices & services** > **Ospa-CompactControl Web S**.
2. Select ⋮ on the controller's entry, then **Delete**.

The integration closes its connection; nothing on the controller changes. To remove the files as well, uninstall it
in the Marketplace.

<!-- ha-marketplace:exclude-start -->
## Development

Requires [uv](https://docs.astral.sh/uv/). Tests never talk to a real controller: they start the simulator from
the API repository (`vendor/`).

```sh
uv sync
uv run pytest
uv run ruff check . && uv run ruff format --check .
scripts/develop --simulator   # Home Assistant on http://localhost:8123 with a simulated controller
uv run scripts/screenshots.py   # the README's screenshots, from a Home Assistant that only knows the simulator
```

See [AGENTS.md](AGENTS.md) for the layout and the rules, and the
[API documentation](https://github.com/jochenschoellig/ospa-compactcontrol-api) for everything about the
controller.
<!-- ha-marketplace:exclude-end -->

## License

[MIT](LICENSE). The license grants no rights to the names Ospa and CompactControl.
