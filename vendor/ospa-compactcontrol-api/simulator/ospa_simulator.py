#!/usr/bin/env python3
"""A simulated Ospa-CompactControl Web S for testing clients without a pool. Standard library only, Python 3.9+.

    python3 simulator/ospa_simulator.py                    ws://127.0.0.1:56525/user, no password, winter
    python3 simulator/ospa_simulator.py --summer           filter pump running, water values changing
    python3 simulator/ospa_simulator.py --password secret  require a password
    python3 simulator/ospa_simulator.py --ignore-writes    never confirm a write (test your timeouts)

It behaves like the real controller as documented in ../docs: login challenge, full state to every client on
every login, deltas, confirmation of writes by broadcasting the new values, the filter pump sequence, a cover
that only reports the last button pressed, at most four connections at once, and closing connections after 5 minutes
without a message from the client (send the heartbeat). Every frame it receives is logged.
"""
import argparse
import base64
import hashlib
import json
import random
import socket
import struct
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LOGIN = ROOT / "examples" / "messages" / "login.jsonl"
GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
MAX_CONNECTIONS = 4  # the real controller accepts no fifth connection
IDLE_TIMEOUT = 300  # seconds without a message from the client, then the real controller closes the connection

COVER_OPEN = [1, 2, 1, 0, 0, 0, 15684]
COVER_CLOSE = [1, 2, 0, 0, 1, 0, 23547861]
COVER_STOP = [1, 1, 0, 0, 0, 0, 0]
ACKNOWLEDGEABLE = {"AlarmLeckageErkannt", "ErrTestAquaStop1", "ErrTestAquaStop2",
                   "AlarmMaxFrischwasserNachspeisung", "AbschaltenWegenDurchflussmangel"}
POOL = {"TempIst_1_2": 26.4, "pHIst": 7.12, "ChlorIst": 0.48, "RedoxIst": 742}  # values with the pump running


def log(text):
    print(time.strftime("%H:%M:%S"), text, flush=True)


class Client:
    def __init__(self, sock, address):
        self.sock, self.address = sock, address
        self.buffer = b""
        self.logged_in = False
        self.send_lock = threading.Lock()

    def handshake(self):
        while b"\r\n\r\n" not in self.buffer:
            self._fill()
        head, self.buffer = self.buffer.split(b"\r\n\r\n", 1)
        lines = head.decode(errors="replace").split("\r\n")
        headers = {k.strip().lower(): v.strip() for k, _, v in (line.partition(":") for line in lines[1:])}
        path = lines[0].split(" ")[1] if len(lines[0].split(" ")) > 1 else ""
        if path != "/user" or "sec-websocket-key" not in headers:
            self.sock.sendall(b"HTTP/1.1 404 Not Found\r\nContent-Length: 0\r\n\r\n")
            return False
        accept = base64.b64encode(hashlib.sha1((headers["sec-websocket-key"] + GUID).encode()).digest()).decode()
        self.sock.sendall(("HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                           f"Sec-WebSocket-Accept: {accept}\r\n\r\n").encode())
        return True

    def _fill(self):
        chunk = self.sock.recv(65536)
        if not chunk:
            raise EOFError
        self.buffer += chunk

    def _need(self, n):
        while len(self.buffer) < n:
            self._fill()

    def receive(self):
        """Returns (opcode, payload) of the next frame."""
        self._need(2)
        opcode, n, pos = self.buffer[0] & 0x0F, self.buffer[1] & 0x7F, 2
        if n == 126:
            self._need(4)
            n, pos = struct.unpack(">H", self.buffer[2:4])[0], 4
        elif n == 127:
            self._need(10)
            n, pos = struct.unpack(">Q", self.buffer[2:10])[0], 10
        self._need(pos + 4 + n)
        mask = self.buffer[pos:pos + 4]
        payload = bytes(b ^ mask[i % 4] for i, b in enumerate(self.buffer[pos + 4:pos + 4 + n]))
        self.buffer = self.buffer[pos + 4 + n:]
        return opcode, payload

    def send(self, text, opcode=0x1):
        data = text.encode() if isinstance(text, str) else text
        n = len(data)
        header = bytes([0x80 | opcode]) + (bytes([n]) if n < 126 else bytes([126]) + struct.pack(">H", n)
                                           if n < 65536 else bytes([127]) + struct.pack(">Q", n))
        with self.send_lock:
            self.sock.sendall(header + data)


class Controller:
    def __init__(self, args):
        self.args = args
        self.clients = []
        self.lock = threading.RLock()
        frames = [json.loads(line) for line in LOGIN.read_text(encoding="utf-8").splitlines() if line.strip()]
        self.full_state = [json.loads(f["data"]) for f in frames
                           if f["dir"] == "in" and f["data"].startswith('{"m_')]
        self.state = {k: v for part in self.full_state for k, v in part.items()}
        if args.summer:
            self.state.update({"m_SbEin": True, "m_FilteranlageBetrieb": True, "m_WasserwerteGueltig": True,
                               "m_TempSoll_1": 28.0, **{"m_" + k: v for k, v in POOL.items()}})
        threading.Thread(target=self._water_values, daemon=True).start()

    # --- sending ---

    def broadcast(self, message):
        """Applies the message to the state and sends it to every logged-in client."""
        with self.lock:
            self.state.update(message)
            text = json.dumps(message, separators=(",", ":"))
            for client in [c for c in self.clients if c.logged_in]:
                try:
                    client.send(text)
                except OSError:
                    pass
        log("→ all " + text)

    def later(self, seconds, message):
        def run():
            time.sleep(seconds)
            self.broadcast(message)
        threading.Thread(target=run, daemon=True).start()

    def send_full_state(self):
        """Every login sends the full state to all logged-in clients, in two messages."""
        with self.lock:
            keys = [list(part) for part in self.full_state]
            for part in keys:
                text = json.dumps({k: self.state[k] for k in part}, separators=(",", ":"), ensure_ascii=False)
                for client in [c for c in self.clients if c.logged_in]:
                    try:
                        client.send(text)
                    except OSError:
                        pass
        log(f"→ all full state ({sum(map(len, keys))} datapoints)")

    # --- a client ---

    def serve(self, client):
        try:
            if not client.handshake():
                return
            client.sock.settimeout(IDLE_TIMEOUT)  # recv() then raises socket.timeout, an OSError: the connection closes
            with self.lock:
                self.clients.append(client)
            challenge = str(int(time.time()) - 900_000_000)  # rises by one per second, like the real one
            client.send(json.dumps({"accessKey": challenge}))
            log(f"{client.address}: connected, challenge {challenge}")
            while True:
                opcode, payload = client.receive()
                if opcode == 0x8:
                    break
                if opcode == 0x9:
                    client.send(payload, opcode=0xA)
                    continue
                if opcode != 0x1:
                    continue
                text = payload.decode(errors="replace")
                log(f"← {client.address}: {text}")
                try:
                    message = json.loads(text)
                except ValueError:
                    log("  ignored: not JSON")
                    continue
                if "accessKeyBack" in message:
                    expected = hashlib.sha1((challenge + self.args.password).encode()).hexdigest()
                    allowed = message["accessKeyBack"] == expected
                    client.send(json.dumps({"accessAllowed": allowed}))
                    if allowed and not client.logged_in:
                        client.logged_in = True
                        self.send_full_state()
                elif client.logged_in:
                    for key, value in message.items():
                        if key.startswith("m_"):
                            self.write(key[2:], value)
        except (EOFError, OSError):
            pass
        finally:
            with self.lock:
                if client in self.clients:
                    self.clients.remove(client)
            client.sock.close()
            log(f"{client.address}: disconnected")

    # --- writes ---

    def write(self, name, value):
        if self.args.ignore_writes:
            log(f"  {name}: not confirmed (--ignore-writes)")
            return
        delay = 0.25
        if name == "TempSoll_1" and isinstance(value, (int, float)) and not isinstance(value, bool):
            self.later(delay, {"m_TempSoll_1": float(min(max(value, 3), 38))})
        elif name == "Uws1SchwimmbeckenEin" and isinstance(value, bool):
            self.later(delay, {"m_Uws1SchwimmbeckenEin": value})
        elif name == "Uws1SchwimmbeckenDimmer" and isinstance(value, int):
            self.later(delay, {"m_Uws1SchwimmbeckenDimmer": min(max(value, 0), 100)})
        elif name == "AppLichtSzene" and isinstance(value, list) and len(value) == 8:
            self.light_scene(value)
        elif name == "FilterpumpeVoruebergehendSchalten" and value in (0, 1, 2):
            self.filter_override(value)
        elif name == "FilterBetriebsart" and value in (0, 1, 2) and not isinstance(value, bool):
            self.filter_mode(value)
        elif name == "AppAbdeckung" and value in (COVER_OPEN, COVER_CLOSE, COVER_STOP):
            pressed = {0: [1, 0, 0, 0, 0, 0, 0], 3: [1, 0, 0, 1, 0, 0, 0], 5: [1, 0, 0, 0, 0, 1, 0]}
            button = 3 if value == COVER_OPEN else 5 if value == COVER_CLOSE else 0
            self.broadcast({"m_AppAbdeckung": pressed[button]})  # every press, even with the same value
        elif name == "RinneEin":
            self.later(delay, {"m_RinneEin": bool(value)})
        elif name in ACKNOWLEDGEABLE and value in (0, False):
            self.later(delay, {"m_" + name: False})
        else:
            log(f"  {name}: not a documented command, ignored (the real controller's reaction is unknown)")

    def light_scene(self, value):
        scene, operation = value[0], value[1]
        buttons = self.state["m_AppLichtBtnFarben"]
        stored = buttons[2 + 6 * scene: 8 + 6 * scene] if 0 <= scene <= 5 else [0] * 6
        if operation == 1:
            self.later(0.25, {"m_LichtSzene": scene, "m_AppLichtSzene": [scene, 0] + stored,
                              "m_Uws1SchwimmbeckenDimmer": 100 if scene == 0 else 0})
        elif operation in (0, 4):
            reply = {"m_AppLichtSzene": [scene, 0] + stored}
            if operation == 4:
                reply["m_Uws1SchwimmbeckenDimmer"] = 100 if self.state["m_LichtSzene"] == 0 else 0
            self.later(0.2, reply)
        elif operation in (2, 3):
            reply = {"m_AppLichtSzene": [scene, 0] + value[2:]}
            if operation == 3 and 0 <= scene <= 5:
                white = value[5]
                button = [max(c, round(white * 0.875)) for c in value[2:5]] + [round(white * 0.875)] + value[6:]
                reply["m_AppLichtBtnFarben"] = buttons[:2 + 6 * scene] + button + buttons[8 + 6 * scene:]
            self.later(0.2, reply)

    def filter_mode(self, value):
        self.broadcast({"m_FilterBetriebsart": value})
        if value == 1 and self.state["m_FilterpumpeVoruebergehendSchalten"]:
            self.later(1, {"m_FilterpumpeVoruebergehendSchalten": 0})
        # The simulator has no clock: in mode 2 the pump only runs while temporarily on.
        running = value == 0 or (value == 2 and self.state["m_FilterpumpeVoruebergehendSchalten"] == 1)
        self.pump(running)

    def filter_override(self, value):
        if self.state["m_FilterBetriebsart"] != 2:
            log("  ignored: FilterBetriebsart is not 2")
            return
        self.broadcast({"m_FilterpumpeVoruebergehendSchalten": value})
        running = value == 1 if value else self.state["m_FilteranlageBetrieb"]  # 0: the simulator has no clock
        self.pump(running)

    def pump(self, running):
        if running == self.state["m_FilteranlageBetrieb"]:
            return
        self.later(2, {"m_SbEin": running, "m_FilteranlageBetrieb": running})
        if running:
            self.later(3, {"m_TempIst_1_2": 21.0, "m_RedoxIst": 711, "m_pHIst": 6.84, "m_ChlorIst": 0.04,
                           "m_WasserwerteGueltig": True})
        else:
            self.later(3, {"m_WasserwerteGueltig": False})

    def _water_values(self):
        """While the pump runs, the values drift towards the pool's values, a few changes every few seconds."""
        while True:
            time.sleep(3)
            with self.lock:
                if not self.state["m_WasserwerteGueltig"]:
                    continue
                change = {}
                for name, target in POOL.items():
                    key = "m_" + name
                    step = {"TempIst_1_2": 0.1, "pHIst": 0.01, "ChlorIst": 0.01, "RedoxIst": 1}[name]
                    current = self.state[key]
                    moved = current + max(-step * 5, min(step * 5, target - current)) * 0.5
                    moved += random.choice((-step, 0, 0, step))
                    moved = int(round(moved)) if name == "RedoxIst" else round(moved, 1 if name == "TempIst_1_2" else 2)
                    if moved != current:
                        change[key] = moved
            if change:
                self.broadcast(change)


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--host", default="127.0.0.1", help="address to listen on (default 127.0.0.1)")
    parser.add_argument("--port", type=int, default=56525)
    parser.add_argument("--password", default="", help="controller password (default: none)")
    parser.add_argument("--summer", action="store_true", help="start with the filter pump running")
    parser.add_argument("--ignore-writes", action="store_true", help="never confirm a write")
    args = parser.parse_args()

    controller = Controller(args)
    server = socket.socket()
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server.bind((args.host, args.port))
    server.listen()
    log(f"simulated controller on ws://{args.host}:{args.port}/user"
        + (" (password set)" if args.password else "") + (" (summer)" if args.summer else "")
        + (" (ignoring writes)" if args.ignore_writes else ""))
    connections = threading.BoundedSemaphore(MAX_CONNECTIONS)

    def handle(sock, name):
        if not connections.acquire(blocking=False):
            # The real controller does not accept a fifth connection: the client's connect times out. The closest a
            # listening socket can get: accept, never answer, and let the client time out.
            log(f"{name}: refused, already {MAX_CONNECTIONS} connections (no answer, the client will time out)")
            try:
                sock.settimeout(30)
                while sock.recv(4096):
                    pass
            except OSError:
                pass
            sock.close()
            return
        try:
            controller.serve(Client(sock, name))
        finally:
            connections.release()

    try:
        while True:
            sock, address = server.accept()
            threading.Thread(target=handle, args=(sock, f"{address[0]}:{address[1]}"), daemon=True).start()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
