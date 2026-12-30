# Simulator

A simulated Ospa-CompactControl Web S on your own computer. Test your client, and especially every write, without
a pool. Python 3.9+, standard library only.

```sh
python3 simulator/ospa_simulator.py                     # winter: pump off, water values not valid
python3 simulator/ospa_simulator.py --summer            # pump running, water values changing
python3 simulator/ospa_simulator.py --password secret   # login with a password
python3 simulator/ospa_simulator.py --ignore-writes     # never confirms a write: test your timeouts
```

Then connect your client to `ws://127.0.0.1:56525/user`. Every received frame is printed.
`--host 0.0.0.0` makes it reachable from a phone or another device on your network.

## What it does

As documented in [docs/](../docs/):

- Login challenge, SHA-1 answer, `accessAllowed`, then the full state from
  [`examples/messages/login.jsonl`](../examples/messages/login.jsonl) in two messages.
- Every login sends the full state to **all** connected clients; every change goes to all clients.
- Confirms the documented commands by broadcasting the new values after about 0.25 s: target temperature, light,
  dimmer, all light scene operations (including the recalculated button colors after *save*), the filter pump
  override and the filter mode (with the pump starting 2 s and the water values 3 s later), gutter cleaning,
  alarm acknowledgements.
- Cover: reports only the last button pressed, every press as its own message, and the web app's stop frame clears
  the button. There is no movement to simulate, because the real controller reports none.
- Ignores undocumented writes (it logs them), because the real controller's reaction is unknown.
- Accepts at most four connections at once. A fifth gets no answer and times out, like on the real controller
  (where already the TCP connection times out).
- Closes a connection after 5 minutes without a message from the client, like the real controller. Send the
  heartbeat.

## What it does not do

- No timer program: the pump only changes when you switch it.
- No faults or warnings, no fresh water refill.
- Values in `--summer` drift slowly towards fixed pool values; they do not model water chemistry.
