# /// script
# requires-python = ">=3.12"
# dependencies = ["playwright>=1.48"]
# ///
"""Take the README's screenshots from a Home Assistant that only knows the simulator.

    uv run scripts/screenshots.py            # writes docs/images/*.png

Starts its own simulator and its own Home Assistant (port 8124, config in screenshots/,
ignored by Git), so no real controller, address or value can end up in a picture. Uses the
installed Google Chrome. Takes about ten minutes: it starts the simulated pump and waits until
the water values settled, for the history picture.
"""

import json
import os
import shutil
import socket
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from datetime import UTC, datetime, timedelta
from pathlib import Path

from playwright.sync_api import Page, sync_playwright

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "screenshots"
IMAGES = ROOT / "docs" / "images"
SIMULATOR = ROOT / "vendor" / "ospa-compactcontrol-api" / "simulator" / "ospa_simulator.py"
PORT = 8124
URL = f"http://127.0.0.1:{PORT}"
CLIENT_ID = f"{URL}/"
ENTRY_ID = "01SCREENSHOTS0000000000000"
DEVICE_NAME = "Pool"
SIZE = {"width": 1280, "height": 860}
DEVICE_HEIGHT = 1240  # the device page, down to the last water value

SETTLING = "binary_sensor.schwimmbad_water_values_settling"
TEMPERATURE = "sensor.schwimmbad_water_temperature"
PH = "sensor.schwimmbad_ph"
PUMP = "binary_sensor.schwimmbad_filter_pump"
OVERRIDE = "select.schwimmbad_filter_pump_override"
LIGHT = "light.schwimmbad_light"


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def write_config(simulator_port: int) -> None:
    """A fresh configuration with one entry: the simulator, controls allowed."""
    shutil.rmtree(CONFIG, ignore_errors=True)
    (CONFIG / "custom_components").mkdir(parents=True)
    (CONFIG / ".storage").mkdir()
    (CONFIG / "custom_components" / "ospa_compactcontrol").symlink_to(
        ROOT / "custom_components" / "ospa_compactcontrol"
    )
    (CONFIG / "configuration.yaml").write_text(
        "frontend:\nconfig:\nhistory:\nlogbook:\n", encoding="utf-8"
    )
    now = datetime.now(UTC).isoformat()
    entry = {
        "created_at": now,
        "data": {"host": "127.0.0.1", "password": "", "port": simulator_port},
        "disabled_by": None,
        "discovery_keys": {},
        "domain": "ospa_compactcontrol",
        "entry_id": ENTRY_ID,
        "minor_version": 1,
        "modified_at": now,
        "options": {"controls": True},
        "pref_disable_new_entities": False,
        "pref_disable_polling": False,
        "source": "user",
        "subentries": [],
        "title": DEVICE_NAME,
        "unique_id": None,
        "version": 1,
    }
    storage = {
        "version": 1,
        "minor_version": 5,
        "key": "core.config_entries",
        "data": {"entries": [entry]},
    }
    (CONFIG / ".storage" / "core.config_entries").write_text(json.dumps(storage), encoding="utf-8")


def post(path: str, data: dict, token: str | None = None, form: bool = False) -> dict:
    body = urllib.parse.urlencode(data).encode() if form else json.dumps(data).encode()
    headers = {"Content-Type": "application/x-www-form-urlencoded" if form else "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    # URL is the local Home Assistant this script started.
    request = urllib.request.Request(URL + path, body, headers)  # noqa: S310
    with urllib.request.urlopen(request, timeout=30) as response:  # noqa: S310
        return json.loads(response.read() or b"{}")


def wait_for_http() -> None:
    deadline = time.monotonic() + 120
    while time.monotonic() < deadline:
        try:
            urllib.request.urlopen(URL, timeout=2).close()
            return
        except OSError:
            time.sleep(1)
    raise RuntimeError("Home Assistant did not start")


def onboard() -> dict:
    """Create the user and finish onboarding. Returns the tokens."""
    code = post(
        "/api/onboarding/users",
        {
            "client_id": CLIENT_ID,
            "name": "Demo",
            "username": "demo",
            "password": "screenshots-only",
            "language": "en",
        },
    )["auth_code"]
    tokens = post(
        "/auth/token",
        {"grant_type": "authorization_code", "code": code, "client_id": CLIENT_ID},
        form=True,
    )
    token = tokens["access_token"]
    post("/api/onboarding/core_config", {}, token)
    post("/api/onboarding/analytics", {}, token)
    post("/api/onboarding/integration", {"client_id": CLIENT_ID, "redirect_uri": CLIENT_ID}, token)
    return tokens


def hass_js(page: Page, script: str, arg=None):
    """Run `script` with `hass` (the frontend's connection) as first argument."""
    return page.evaluate(
        f"async (arg) => {{ const hass = document.querySelector('home-assistant').hass; "
        f"return await ({script})(hass, arg); }}",
        arg,
    )


def state(token: str, entity_id: str) -> str | None:
    request = urllib.request.Request(  # noqa: S310
        f"{URL}/api/states/{entity_id}", headers={"Authorization": f"Bearer {token}"}
    )
    with urllib.request.urlopen(request, timeout=30) as response:  # noqa: S310
        return json.loads(response.read())["state"]


def call(token: str, domain: str, service: str, data: dict) -> None:
    post(f"/api/services/{domain}/{service}", data, token)


def wait_until(check, timeout: float, what: str) -> None:
    deadline = time.monotonic() + timeout
    while not check():
        if time.monotonic() > deadline:
            raise RuntimeError(f"timed out waiting for {what}")
        time.sleep(1)


def open_page(page: Page, path: str) -> None:
    page.goto(URL + path)
    page.wait_for_function("document.querySelector('home-assistant')?.hass?.connected")
    page.wait_for_timeout(2500)


def shoot(context_factory, name: str, take, height: int = SIZE["height"]) -> None:
    """One light picture: the Marketplace shows no <picture>, so there is no dark variant."""
    page = context_factory(height)
    take(page)
    page.screenshot(path=str(IMAGES / f"{name}.png"))
    page.context.close()
    print(f"  {name}.png", flush=True)


def record_pump_start(token: str) -> tuple[datetime, datetime]:
    """A pump start, as in the morning: off for a while, then on until the values settled."""
    print("Pump off for two minutes, then on until the water values settled …", flush=True)
    time.sleep(120)
    started = datetime.now(UTC)
    call(token, "select", "select_option", {"entity_id": OVERRIDE, "option": "on"})
    wait_until(lambda: state(token, SETTLING) == "on", 30, "the settling hint")
    wait_until(lambda: state(token, SETTLING) == "off", 900, "settled values")
    time.sleep(60)
    call(token, "light", "turn_on", {"entity_id": LIGHT, "effect": "scene_3"})
    return started, datetime.now(UTC)


def main() -> None:
    IMAGES.mkdir(parents=True, exist_ok=True)
    simulator_port = free_port()
    write_config(simulator_port)
    simulator = subprocess.Popen(
        [sys.executable, "-I", str(SIMULATOR), "--port", str(simulator_port)],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    hass = subprocess.Popen(
        ["uv", "run", "hass", "--config", str(CONFIG)],
        cwd=ROOT,
        # The port in configuration.yaml would be a pending HTTP config that reverts after 5 min.
        env={**os.environ, "SETUP_PORT": str(PORT)},
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        wait_for_http()
        tokens = onboard()
        stored = {
            "hassUrl": URL,
            "clientId": CLIENT_ID,
            "expires": int(time.time() * 1000) + tokens["expires_in"] * 1000,
            "refresh_token": tokens["refresh_token"],
            "access_token": tokens["access_token"],
            "token_type": "Bearer",
        }
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(channel="chrome")

            def new_page(height: int = SIZE["height"]) -> Page:
                context = browser.new_context(
                    viewport={**SIZE, "height": height},
                    device_scale_factor=2,
                    color_scheme="light",
                    locale="en-US",
                )
                context.add_init_script(
                    f"localStorage.setItem('hassTokens', {json.dumps(json.dumps(stored))});"
                    "localStorage.setItem('selectedLanguage', '\"en\"');"
                    "localStorage.setItem('dockedSidebar', '\"docked\"');"
                )
                return context.new_page()

            started, ended = record_pump_start(tokens["access_token"])

            page = new_page()
            open_page(page, "/config/devices/dashboard")
            device_id = hass_js(
                page,
                "async (hass, entry) => (await hass.callWS({type: 'config/device_registry/list'}))"
                ".find((d) => d.config_entries.includes(entry)).id",
                ENTRY_ID,
            )
            hass_js(
                page,
                "(hass, arg) => hass.callWS({type: 'config/device_registry/update', "
                "device_id: arg.id, name_by_user: arg.name})",
                {"id": device_id, "name": DEVICE_NAME},
            )
            page.context.close()

            print("Screenshots:", flush=True)
            shoot(
                new_page,
                "device",
                lambda p: open_page(p, f"/config/devices/device/{device_id}"),
                height=DEVICE_HEIGHT,
            )
            start = (started - timedelta(minutes=2)).isoformat()
            entities = ",".join((TEMPERATURE, PH, SETTLING, PUMP))
            shoot(
                new_page,
                "history",
                lambda p: open_page(
                    p,
                    f"/history?entity_id={entities}&start_date={urllib.parse.quote(start)}"
                    f"&end_date={urllib.parse.quote(ended.isoformat())}",
                ),
            )

            def light(p: Page) -> None:
                open_page(p, f"/config/devices/device/{device_id}")
                p.evaluate(
                    "(id) => document.querySelector('home-assistant').dispatchEvent(new "
                    "CustomEvent('hass-more-info', {detail: {entityId: id}, bubbles: true, "
                    "composed: true}))",
                    LIGHT,
                )
                p.wait_for_timeout(2000)

            shoot(new_page, "light", light)

            def options(p: Page) -> None:
                open_page(p, "/config/integrations/integration/ospa_compactcontrol")
                p.get_by_role("button", name="Configure").first.click()
                p.wait_for_timeout(2000)

            shoot(new_page, "options", options)
            browser.close()
    finally:
        hass.terminate()
        simulator.terminate()
        hass.wait(timeout=60)
        simulator.wait(timeout=10)


if __name__ == "__main__":
    main()
